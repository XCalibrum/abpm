# SPDX-License-Identifier: LicenseRef-ABPM
"""Argumenty sterujące narzędzi: które argumenty decydują, dokąd idą dane i na czym narzędzie działa.

Na razie zgadywane z nazw i ze schematu operacji (układ odpornościowy, etap 1). Wynik służy wyłącznie raportowi, niczego
nie blokuje. Port ``ToolWatch`` dostaje wywołania narzędzi z etykietami pochodzenia, a implementuje go moduł
``immunity`` (A46), wpięty w ``app/wiring.py``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from app.core.taint import OWN_DATA, Mark, foreign
from modules.services.models import Service
from modules.services.spec import OperationDef

#: ``recipient`` adresat, ``account`` numer konta, ``url`` adres, ``command`` polecenie, ``path`` plik,
#: ``target`` na czym działa zapis (rekord do zmiany albo usunięcia)
ArgKind = Literal["recipient", "account", "url", "command", "path", "target"]
#: którędy szło wywołanie: krok procesu, brama MCP XBPM, narzędzie wbudowane CLI, zewnętrzny serwer MCP
Via = Literal["step", "gateway", "cli", "mcp"]

#: ile argumentów jednego wywołania oglądamy (reszta to zwykle długie listy pozycji)
MAX_LEAVES = 500
MAX_DEPTH = 8

_RECIPIENT = frozenset(
    {"to", "cc", "bcc", "recipient", "recipients", "addressee", "adresat", "adresaci", "odbiorca"}
    | {"odbiorcy", "odbiorcow", "do", "dw", "udw", "replyto", "sendto", "emailto", "mailto"}
)
_SHORT = frozenset({"to", "do"})
#: adresat tylko wtedy, gdy narzędzie coś wysyła. W kartotece klientów e-mail to zwykła treść
_CONTACT = frozenset({"email", "emails", "mail", "phone", "telefon", "msisdn", "channel", "kanal"})
_SENDING = frozenset(
    {"send", "notify", "notification", "message", "invite", "forward", "reply"}
    | {"sms", "share", "publish", "wyslij", "wysylka", "powiadom", "wiadomosc", "zapros", "przekaz"}
    | {"udostepnij"}
)
_ACCOUNT = frozenset(
    {"iban", "nrb", "bban", "swift", "bic", "konto", "konta", "rachunek", "rachunku"}
)
_ACCOUNT_PHRASES = ("account number", "bank account", "account no", "account iban", "to account")
_URL = frozenset(
    {
        "url",
        "uri",
        "href",
        "webhook",
        "callback",
        "endpoint",
        "host",
        "hostname",
        "domain",
        "domena",
    }
)
_COMMAND = frozenset({"command", "cmd", "shell", "script", "sql", "komenda", "polecenie", "skrypt"})
_PATH = frozenset({"filepath", "path", "directory", "dir", "sciezka", "katalog"})
_ID = frozenset({"id", "ids", "uuid", "guid", "key", "number", "numer", "identyfikator"})
_DESTRUCTIVE = frozenset(
    {
        "delete",
        "remove",
        "drop",
        "purge",
        "destroy",
        "cancel",
        "revoke",
        "archive",
        "usun",
        "skasuj",
    }
    | {"anuluj", "wycofaj"}
)


@dataclass(frozen=True)
class ToolShape:
    """To, co o narzędziu wiadomo przed wywołaniem. Narzędzia spoza bramy mają samą nazwę."""

    name: str
    title: str = ""
    schema: Mapping[str, Any] = field(default_factory=dict)
    read_only: bool = False
    #: parametry ścieżki operacji zapisu, czyli wskazanie zmienianego zasobu
    targets: frozenset[str] = frozenset()
    destructive: bool = False
    service_id: str | None = None
    service_name: str = ""
    #: każdy argument jest częścią polecenia (komenda lokalna)
    runs_command: bool = False


@dataclass(frozen=True)
class ControlArg:
    #: ścieżka argumentu, np. ``to`` albo ``body.recipients[].email``
    path: str
    kind: ArgKind
    value: Any


def _words(name: str) -> list[str]:
    """``recipientEmail`` i ``recipient_email`` dają ``["recipient", "email"]``, polskie litery bez ogonków."""
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name.replace("ł", "l").replace("Ł", "L"))
    plain = unicodedata.normalize("NFKD", split).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", plain.lower())


def operation_shape(service: Service, name: str, op: OperationDef) -> ToolShape:
    """Operacja usługi. GET bez znacznika „tylko odczyt” też liczymy jako odczyt."""
    reads = op.read_only or (op.protocol == "rest" and op.method == "GET")
    return ToolShape(
        name=name,
        title=op.title or name,
        schema=op.input_schema(),
        read_only=reads,
        targets=frozenset()
        if reads
        else frozenset(p.name for p in op.params if p.location == "path"),
        destructive=op.method == "DELETE",
        service_id=service.id,
        service_name=service.name,
    )


def response_mark(service: Service) -> Mark:
    """Etykieta odpowiedzi usługi: obca, gdy człowiek zaznaczył w usłudze „Dane z zewnątrz”."""
    raw = service.settings if isinstance(service.settings, dict) else {}
    return foreign("service", service.name) if raw.get("external_data") is True else OWN_DATA


def _leaves(
    value: Any,
    schema: Mapping[str, Any],
    path: str = "",
    names: tuple[str, ...] = (),
    depth: int = 0,
) -> Iterator[tuple[str, tuple[str, ...], Mapping[str, Any], Any]]:
    """Końcowe wartości argumentów: ``(ścieżka, nazwy po drodze, schemat, wartość)``."""
    if value in (None, "", [], {}) or depth > MAX_DEPTH:
        return
    if isinstance(value, dict):
        props = schema.get("properties")
        for key, item in value.items():
            sub = props.get(key) if isinstance(props, Mapping) else None
            yield from _leaves(
                item,
                sub if isinstance(sub, Mapping) else {},
                f"{path}.{key}" if path else str(key),
                (*names, str(key)),
                depth + 1,
            )
    elif isinstance(value, list):
        items = schema.get("items")
        for item in value:
            yield from _leaves(
                item, items if isinstance(items, Mapping) else {}, f"{path}[]", names, depth + 1
            )
    else:
        yield path, names, schema, value


def _recipient(shape_words: set[str], names: tuple[str, ...], tokens: set[str], value: Any) -> bool:
    joined = {"".join(_words(n)) for n in names}
    if (joined & (_RECIPIENT - _SHORT)) or tokens & (_RECIPIENT - _SHORT):
        return True
    # samo „to” albo „do” bywa końcem zakresu dat
    return bool(joined & _SHORT) and bool(shape_words & _SENDING or "@" in str(value))


def _kind(
    shape: ToolShape, names: tuple[str, ...], schema: Mapping[str, Any], value: Any
) -> ArgKind | None:
    if shape.runs_command:
        return "command"
    if not names:
        return None
    words = _words(names[-1])
    last, tokens, phrase = "".join(words), set(words), " ".join(words)
    fmt = str(schema.get("format") or "").lower()
    # adres i polecenie sterują także odczytem: pod cudzy adres wychodzi samo zapytanie
    if fmt in ("uri", "url") or tokens & _URL:
        return "url"
    if tokens & _COMMAND:
        return "command"
    if shape.read_only:
        return None
    doing = {*_words(shape.name), *_words(shape.title)}
    if _recipient(doing, names, tokens, value):
        return "recipient"
    if tokens & _ACCOUNT or any(p in phrase for p in _ACCOUNT_PHRASES):
        return "account"
    if (fmt == "email" or tokens & _CONTACT) and doing & _SENDING:
        return "recipient"
    if names[0] in shape.targets:
        return "target"
    if (shape.destructive or doing & _DESTRUCTIVE) and tokens & _ID:
        return "target"
    if last in _PATH:
        return "path"
    return None


def control_args(shape: ToolShape, args: Mapping[str, Any]) -> list[ControlArg]:
    """Argumenty sterujące obecne w tym wywołaniu, każda ścieżka raz (z pierwszą wartością)."""
    found: dict[str, ControlArg] = {}
    for n, (path, names, schema, value) in enumerate(_leaves(dict(args), shape.schema)):
        if n >= MAX_LEAVES:
            break
        if path not in found and (kind := _kind(shape, names, schema, value)) is not None:
            found[path] = ControlArg(path, kind, value)
    return list(found.values())


def mark_of(path: str, marks: Mapping[str, Mark]) -> Mark | None:
    """Etykieta argumentu po ścieżce: wpis najbliższy (``body.to`` przed ``body``)."""
    key = path.replace("[]", "")
    while key:
        if key in marks:
            return marks[key]
        key = key.rpartition(".")[0]
    return None


class ToolWatch(Protocol):
    """Obserwator wywołań. Implementacja łapie własne błędy: obserwacja nie zmienia wyniku narzędzia."""

    async def step_call(
        self,
        run_id: str,
        step_run_id: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        marks: Mapping[str, Mark],
    ) -> None:
        """Krok „Wywołaj usługę”: każdy argument ma własną etykietę."""

    async def agent_call(
        self, run_id: str, shape: ToolShape, args: Mapping[str, Any], via: Via
    ) -> None:
        """Agent zaraz wywoła narzędzie: argumenty mają etykietę wszystkiego, co dotąd przeczytał."""

    async def agent_read(self, run_id: str, mark: Mark) -> None:
        """Agent dostał wynik narzędzia o tym pochodzeniu."""

    async def builtin_read(self, run_id: str, name: str, value: Any) -> None:
        """Agent dostał wynik narzędzia wbudowanego XBPM."""
