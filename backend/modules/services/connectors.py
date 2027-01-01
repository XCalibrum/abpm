# SPDX-License-Identifier: LicenseRef-ABPM
"""Port łączników: usługa zewnętrzna, z którą rozmawia się zapytaniami, a nie żądaniami HTTP (np. baza danych).

XBPM nie zna żadnego konkretnego systemu. Łącznik dostarcza dodatek (``router.connectors``, opis: ``modules/addons/AGENT.md``),
a platforma robi to, co wspólne dla wszystkich: środowiska, sejf poświadczeń, kontrolę adresu, limity, audyt, dziennik
skutków, poczekalnię, MOCK i wystawienie operacji jako narzędzi MCP oraz kroku „Wywołaj usługę”.

Łącznik to obiekt z polami i metodami (sprawdzanymi przy użyciu, bez dziedziczenia):

- ``label`` ``{"pl", "en"}``, ``language`` (``sql``, ``json``, ``command``: jak edytor koloruje treść), ``example``,
  ``keywords`` (opcjonalne słowa języka do podpowiedzi w edytorze), ``ai_guide`` (opcjonalna instrukcja ``{"pl", "en"}``
  dla pomocy AI przy zapytaniach, administrator może ją zmienić w Ustawieniach),
- ``fields``: pola połączenia ``{key, label, type: text|number|boolean|choice, required, default, choices, hint}``,
- ``credentials``: dozwolone rodzaje poświadczeń z sejfu, ``credential_required``,
- ``clean(options) -> (options, address)``: sprawdzone pola i adres dla ludzi (bez sekretów),
- ``targets(options) -> [(host, port)]``: dokąd naprawdę się połączy (XBPM sprawdza każdy adres),
- ``check(text) -> {"problems": [{"message", "line", "column"}], "read_only", "params", "formatted"}``,
- ``async test(conn) -> str``: wersja albo opis serwera,
- ``async run(conn, text, values, max_rows=, read_only=) -> {"columns": [{"name", "type"}], "rows": [{}], "truncated",
  "affected"}``,
- ``async resources(conn, q, limit, offset) -> {"items": [{"name", "kind", "description"}], "total"}``,
- ``async describe(conn, name) -> {"columns": [{"name", "type", "nullable"}], "key": [..]}``, opcjonalnie
  ``writes`` (które z ``insert``, ``update``, ``delete`` działają, brak = wszystkie),
- ``commands() -> {"resources": [..], "describe": [..]}``: opcjonalnie polecenia, które naprawdę idą do systemu przy
  liście tabel i przy kolumnach tabeli (ekran operacji pokazuje je człowiekowi). Łącznik z ``catalog`` dostaje tu
  ``commands(values)`` z poleceniami zmienionymi przez administratora,
- ``catalog``: opcjonalne polecenia listy tabel i kolumn, które administrator może zmienić w Ustawieniach
  ``[{key, label: {pl, en}, hint: {pl, en}, language: sql|json|command|text, default}]``. Zmienione wartości łącznik
  dostaje w ``conn.extra["catalog"]`` (brak klucza = ``default``), a ``check_catalog(key, text) -> str | None`` opisuje
  błąd treści, zanim trafi do zapisu,
- ``async hints(conn, known) -> str``: opcjonalny dopisek do opisu danych dla pomocy AI (np. indeksy), bez wartości
  z danych. ``known`` to zapytania tej usługi, które już istnieją,

a dla obiektów zewnętrznych (``source`` to ``{"resource": nazwa}`` albo ``{"query": treść}``, ``where`` to ``None`` albo drzewo
``{"op": "and"|"or", "items": [..]}`` z liśćmi ``{"column", "type", "op", "value"}``, ``op``: eq, ne, gt, gte, lt, lte, contains,
null, not_null oraz ``{"op": "never"}``, a ``ne`` obejmuje też wiersze bez wartości i ``contains`` nie rozróżnia wielkości liter):

- ``async select(conn, source, columns=, where=, order=[(kolumna, malejąco)], limit=, offset=) -> {"rows": [{}], "total"}``,
- ``async aggregate(conn, source, groups=[{"column", "type", "by_day"}], column=, where=, limit=) -> [{"groups": [..], "rows",
  "count", "sum", "min", "max"}]``,
- ``async insert(conn, resource, key=[..], values=) -> {kolumna klucza: wartość}``,
- ``async update(conn, resource, key={}, values=) -> liczba wierszy``, ``async delete(conn, resource, key={}) -> liczba``.

``conn`` to ``Connection``. ``conn.extra["any_order"]`` przy ``select`` znaczy, że nikt nie wybrał kolejności. Parametry w treści zapytania są zawsze wiązane przez sterownik, nigdy wklejane w tekst.
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import re
import time
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from datetime import time as clock
from decimal import Decimal
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import world
from app.core.errors import DomainError, Issue, ValidationFailed
from app.core.outbound import HttpFactory, OutboundDenied
from app.core.redaction import redact_message
from modules.credentials import CredentialStore, ResolvedCredential
from modules.services.auth import TokenCache
from modules.services.client import CallResult, check_value
from modules.services.errors import ServiceCallError
from modules.services.spec import MAX_QUERY_CHARS, OperationDef

#: ``Service.format`` usługi z łącznikiem. Który łącznik, mówi ``settings.connector`` (``<dodatek>.<rodzaj>``)
FORMAT = "connector"
PROTOCOL = "query"
#: argumenty operacji z zapytaniem podawanym przy wywołaniu i operacji „lista tabel”
QUERY_ARG, VALUES_ARG = "query", "params"
SEARCH_ARG, RESOURCE_ARG = "search", "resource"
#: typy kolumn wspólne dla wszystkich łączników
COLUMN_TYPES = ("text", "integer", "number", "boolean", "date", "datetime", "json")
MAX_RESULT_BYTES = 2 * 1024 * 1024
MAX_CELL_CHARS = 20_000
MAX_OPTIONS_CHARS = 20_000
#: zapisy wiersza, które umie tabela
WRITES = ("insert", "update", "delete")
PARAM_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


@dataclass
class Connection:
    """Wszystko, czego łącznik potrzebuje do jednego połączenia. Żyje tylko w czasie wywołania."""

    options: dict[str, Any]
    credential: ResolvedCredential | None
    #: klient HTTP z ochroną adresów dla systemów, z którymi rozmawia się przez REST
    http: HttpFactory
    tokens: TokenCache
    timeout: float
    extra: dict[str, Any] = field(default_factory=dict)


class Provider(Protocol):
    """Skąd biorą się łączniki (implementacja: ``modules/addons``)."""

    def connectors(self) -> dict[str, Any]:
        """Włączone łączniki: ``<dodatek>.<rodzaj>`` → łącznik."""
        ...


#: wpinane w ``modules/addons/router.py``
PROVIDERS: list[Provider] = []


def available() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for provider in PROVIDERS:
        out.update(provider.connectors())
    return out


def get(key: str) -> Any:
    found = available().get(key)
    if found is None:
        raise DomainError(
            "services.connector_missing",
            f"System „{key or '?'}” jest niedostępny. Włącz go w Ustawieniach, w zakładce Dodatki.",
            status_code=409,
        )
    return found


def catalog_items(connector: Any) -> list[dict[str, Any]]:
    """Polecenia listy tabel i kolumn, które administrator może zmienić."""
    return [
        {
            "key": str(item["key"]),
            "label": item["label"],
            "hint": item.get("hint") or {},
            "language": item.get("language") or "text",
            "default": str(item.get("default") or ""),
        }
        for item in getattr(connector, "catalog", None) or []
    ]


def catalog_values(key: str, connector: Any, custom: dict[str, Any]) -> dict[str, str]:
    """Zmienione polecenia tego łącznika z ustawienia ``services.catalog_commands`` (``<łącznik>/<polecenie>``)."""
    known = {item["key"] for item in catalog_items(connector)}
    prefix = f"{key}/"
    return {
        name[len(prefix) :]: str(text)
        for name, text in custom.items()
        if name.startswith(prefix) and name[len(prefix) :] in known and str(text).strip()
    }


def check_catalog(connector: Any, name: str, text: str) -> str:
    """Treść zmienionego polecenia po sprawdzeniu przez łącznik. Pusta znaczy powrót do domyślnego."""
    items = {item["key"]: item for item in catalog_items(connector)}
    if name not in items:
        raise DomainError(
            "services.catalog_unknown",
            f"Ten system nie ma polecenia „{name}” do zmiany.",
            status_code=404,
        )
    text = text.strip()
    if not text or text == items[name]["default"].strip():
        return ""
    problem = (
        f"Polecenie ma najwyżej {MAX_QUERY_CHARS} znaków."
        if len(text) > MAX_QUERY_CHARS
        else connector.check_catalog(name, text)
        if hasattr(connector, "check_catalog")
        else None
    )
    if problem:
        raise ValidationFailed(
            str(problem)[:500], [Issue("services.catalog", str(problem)[:500], "text")]
        )
    return text


def to_dict(key: str, connector: Any, custom: dict[str, Any] | None = None) -> dict[str, Any]:
    items = catalog_items(connector)
    values = catalog_values(key, connector, custom or {})
    if not hasattr(connector, "commands"):
        commands: dict[str, Any] = {}
    else:
        commands = connector.commands(values) if items else connector.commands()
    return {
        "id": key,
        "label": connector.label,
        "language": connector.language,
        "example": getattr(connector, "example", ""),
        "keywords": [str(k) for k in getattr(connector, "keywords", [])][:500],
        "commands": {k: [str(x) for x in commands.get(k) or []] for k in ("resources", "describe")},
        "catalog": [{**item, "custom": values.get(item["key"], "")} for item in items],
        "fields": connector.fields,
        "credentials": list(connector.credentials),
        "credential_required": bool(getattr(connector, "credential_required", False)),
    }


# ---------------------------------------------------------------- ustawienia połączenia


def clean_options(connector: Any, options: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Pola połączenia sprawdzone według deklaracji łącznika, a potem przez niego samego."""
    issues: list[Issue] = []
    fields = {str(f["key"]): f for f in connector.fields}
    for name in sorted(set(options) - set(fields)):
        issues.append(Issue("services.option", f"Nieznane pole „{name}”.", f"options.{name}"))
    out: dict[str, Any] = {}
    for name, spec in fields.items():
        value, label = options.get(name), str(spec["label"].get("pl") or name)
        if isinstance(value, str):
            value = value.strip()
        if value in (None, ""):
            value = spec.get("default")
        problem = _option_problem(spec, value)
        if problem:
            issues.append(Issue("services.option", f"{label}: {problem}", f"options.{name}"))
        elif value not in (None, ""):
            out[name] = int(value) if spec["type"] == "number" else value
    if len(json.dumps(out, ensure_ascii=False, default=str)) > MAX_OPTIONS_CHARS:
        issues.append(Issue("services.option", "Ustawienia są zbyt długie.", "options"))
    if issues:
        raise ValidationFailed("Popraw ustawienia połączenia.", issues)
    try:
        cleaned, address = connector.clean(out)
    except ValueError as exc:
        raise ValidationFailed(str(exc), [Issue("services.option", str(exc), "options")]) from None
    return dict(cleaned), str(address)[:2000]


def _option_problem(spec: dict[str, Any], value: Any) -> str | None:
    if value in (None, ""):
        return "uzupełnij to pole." if spec.get("required") else None
    kind = spec["type"]
    if kind == "boolean":
        return None if isinstance(value, bool) else "oczekiwano wartości tak/nie."
    if kind == "number":
        return check_value({"type": "integer", "minimum": 0}, value)
    if not isinstance(value, str):
        return "oczekiwano tekstu."
    if kind == "choice" and value not in [c["value"] for c in spec.get("choices") or []]:
        return "wybierz wartość z listy."
    return None


# ---------------------------------------------------------------- treść zapytania


def check(connector: Any, text: str) -> dict[str, Any]:
    """Sprawdzenie treści: błędy z miejscem, czy tylko czyta, nazwy parametrów i treść po sformatowaniu."""
    if not text.strip():
        found: dict[str, Any] = {"problems": [{"message": "Wpisz zapytanie."}]}
    elif len(text) > MAX_QUERY_CHARS:
        found = {"problems": [{"message": f"Zapytanie ma najwyżej {MAX_QUERY_CHARS} znaków."}]}
    else:
        found = connector.check(text)
    problems = [
        {
            "message": str(p.get("message") or "Błąd zapytania.")[:500],
            "line": p.get("line"),
            "column": p.get("column"),
        }
        for p in found.get("problems") or []
    ]
    params = list(dict.fromkeys(str(p) for p in found.get("params") or []))
    for name in params:
        if not PARAM_NAME.fullmatch(name):
            problems.append(
                {"message": f"Niepoprawna nazwa parametru: {name}.", "line": None, "column": None}
            )
    return {
        "ok": not problems,
        "problems": problems,
        # bez pewności zapytanie liczy się jako zapis
        "read_only": not problems and found.get("read_only") is True,
        "params": params,
        "formatted": str(found.get("formatted") or text),
    }


def settle(connector: Any, op: OperationDef) -> OperationDef:
    """Operacja gotowa do zapisu: treść poprawna, parametry zgodne z treścią, ``read_only`` ustalone z treści."""
    assert op.query is not None
    if op.query.mode == "catalog":
        return op.model_copy(update={"read_only": True, "params": []})
    if op.query.mode == "free":
        return op.model_copy(update={"params": []})
    found = check(connector, op.query.text)
    if not found["ok"]:
        raise ValidationFailed(
            "Popraw zapytanie.",
            [Issue("services.query", _place(p), "operation.query.text") for p in found["problems"]],
        )
    known = {p.name: p for p in op.params}
    params = [
        known[name].model_dump(by_alias=True) if name in known else _new_param(name)
        for name in found["params"]
    ]
    return OperationDef.model_validate(
        {**op.model_dump(by_alias=True), "params": params, "read_only": found["read_only"]}
    )


def _new_param(name: str) -> dict[str, Any]:
    return {"name": name, "location": "bind", "required": True, "schema": {"type": "string"}}


def _place(problem: dict[str, Any]) -> str:
    line = problem.get("line")
    return f"{problem['message']} (wiersz {line})" if line else str(problem["message"])


def default_operations() -> dict[str, dict[str, Any]]:
    """Operacje nowej usługi: co jest w systemie, dowolny odczyt i (wyłączony) dowolny zapis."""
    raw: dict[str, dict[str, Any]] = {
        "zasoby": {
            "title": "Lista tabel i kolumn",
            "description": "Bez argumentu resource: tabele (kolekcje, indeksy) systemu. Z nim: kolumny wskazanej tabeli.",
            "query": {"mode": "catalog"},
            "read_only": True,
        },
        "zapytanie": {
            "title": "Zapytanie",
            "description": "Wykonuje podane zapytanie, które tylko czyta. Wartości podawaj w params, nie w treści.",
            "query": {"mode": "free"},
            "read_only": True,
        },
        "zmiana": {
            "title": "Zmiana danych",
            "description": "Wykonuje podane polecenie, które zmienia dane. Wartości podawaj w params, nie w treści.",
            "query": {"mode": "free"},
            "read_only": False,
            "enabled": False,
        },
    }
    return {
        name: OperationDef.model_validate({**op, "protocol": PROTOCOL}).model_dump(by_alias=True)
        for name, op in raw.items()
    }


# ---------------------------------------------------------------- argumenty


def _bad(message: str) -> ServiceCallError:
    return ServiceCallError(message, code="service.bad_args")


def check_args(op: OperationDef, args: dict[str, Any]) -> None:
    """Argumenty względem schematu operacji, zanim cokolwiek wyjdzie."""
    schema = op.input_schema()
    props = schema["properties"]
    if unknown := sorted(set(args) - set(props)):
        raise _bad(f"Nieznany parametr: {unknown[0]}.")
    for name in schema.get("required") or []:
        if args.get(name) in (None, ""):
            raise _bad(f"Brak wymaganego parametru „{name}”.")
    for name, value in args.items():
        if value is None:
            continue
        if name == VALUES_ARG and op.query is not None and op.query.mode == "free":
            if not isinstance(value, dict):
                raise _bad(f"Parametr „{name}”: oczekiwano obiektu z wartościami.")
        elif problem := check_value(props[name], value):
            raise _bad(f"Parametr „{name}”: {problem}")


def _typed(schema: dict[str, Any], value: Any) -> Any:
    """Liczba z formularza przychodzi tekstem, a baza rozróżnia typy."""
    if isinstance(value, str) and schema.get("type") in ("integer", "number"):
        return int(value) if schema["type"] == "integer" else float(value)
    return value


def _bound(op: OperationDef, args: dict[str, Any]) -> dict[str, Any]:
    return {
        p.name: p.fixed if p.fixed is not None else _typed(p.schema_, args.get(p.name))
        for p in op.params
    }


# ---------------------------------------------------------------- wynik


def plain(value: Any) -> Any:
    """Wartość z bazy jako JSON: liczby dokładne bez utraty cyfr, daty ISO, bajty jako base64, reszta tekstem."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, str):
        return value if len(value) <= MAX_CELL_CHARS else value[:MAX_CELL_CHARS] + "…"
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        if value == value.to_integral_value() and abs(value) < 10**18:
            return int(value)
        number = float(value)
        return number if Decimal(repr(number)) == value else str(value)
    if isinstance(value, datetime | date | clock):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes | bytearray | memoryview):
        return plain(base64.b64encode(bytes(value)).decode())
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [plain(v) for v in value]
    return plain(str(value))


def _result(found: dict[str, Any], max_rows: int) -> dict[str, Any]:
    """Wynik zapytania przycięty do limitu wierszy i rozmiaru, z uczciwym znacznikiem ``truncated``."""
    rows: list[dict[str, Any]] = []
    size, truncated = 0, bool(found.get("truncated"))
    for raw in found.get("rows") or []:
        if len(rows) >= max_rows:
            truncated = True
            break
        row = plain(raw)
        size += len(json.dumps(row, ensure_ascii=False).encode())
        if size > MAX_RESULT_BYTES:
            truncated = True
            break
        rows.append(row)
    out: dict[str, Any] = {
        "columns": found.get("columns") or [],
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }
    if found.get("affected") is not None:
        out["affected"] = int(found["affected"])
    return out


# ---------------------------------------------------------------- połączenie i wykonanie


async def connect(
    connector: Any,
    options: dict[str, Any],
    cred_id: str | None,
    *,
    credentials: CredentialStore,
    http: HttpFactory,
    tokens: TokenCache,
    timeout: float,
    run_id: str | None = None,
    audit_in: AsyncSession | None = None,
    catalog: dict[str, str] | None = None,
) -> Connection:
    """Sprawdza adresy i poświadczenie. Samo połączenie otwiera łącznik przy pierwszym użyciu. ``catalog`` to polecenia
    listy tabel i kolumn zmienione przez administratora."""
    if cred_id is None and getattr(connector, "credential_required", False):
        raise ServiceCallError(
            "Wybierz poświadczenie dla tego środowiska usługi.", code="service.credential_missing"
        )
    for host, port in connector.targets(options):
        try:
            await http.policy.acheck_host(str(host), int(port))
        except OutboundDenied as exc:
            raise ServiceCallError(
                f"Adres usługi jest zablokowany: {exc.message}",
                technical=exc.technical,
                code="service.denied",
            ) from exc
    cred = await credentials.resolve(cred_id, run_id=run_id, audit_in=audit_in) if cred_id else None
    if cred is not None and cred.kind not in connector.credentials:
        raise ServiceCallError(
            "Ten system nie przyjmuje poświadczenia tego rodzaju.", code="service.credential_kind"
        )
    return Connection(options, cred, http, tokens, timeout, {"catalog": dict(catalog or {})})


def _clean_error(exc: BaseException, conn: Connection) -> str:
    """Komunikat systemu bez sekretów: wartości z sejfu znikają, nawet gdy sterownik je zacytował."""
    text = " ".join(str(exc).split()) or type(exc).__name__
    for value in conn.credential.secret.values() if conn.credential else ():
        if len(value) >= 4:
            text = text.replace(value, "***")
    return redact_message(text)[:600]


async def guarded[T](conn: Connection, work: Awaitable[T]) -> T:
    """Limit czasu i błędy sterownika jako komunikaty dla człowieka. Po utracie połączenia albo czasu skutek zapisu
    jest niepewny (kody ``service.timeout`` i ``service.unreachable``), odrzucone zapytanie niczego nie zmieniło."""
    try:
        return await asyncio.wait_for(work, conn.timeout + 5)
    except DomainError:
        raise
    except OutboundDenied as exc:
        raise ServiceCallError(
            f"Adres usługi jest zablokowany: {exc.message}",
            technical=exc.technical,
            code="service.denied",
        ) from exc
    except TimeoutError as exc:
        raise ServiceCallError(
            "System nie odpowiedział w wyznaczonym czasie.", retryable=True, code="service.timeout"
        ) from exc
    except OSError as exc:
        raise ServiceCallError(
            "Nie udało się połączyć z systemem. Sprawdź adres i dostępność serwera.",
            technical=_clean_error(exc, conn),
            retryable=True,
            code="service.unreachable",
        ) from exc
    except Exception as exc:
        raise ServiceCallError(
            f"System odrzucił zapytanie: {_clean_error(exc, conn)}", code="service.query_failed"
        ) from exc


async def execute(
    connector: Any, conn: Connection, op: OperationDef, args: dict[str, Any]
) -> CallResult:
    """Jedno wywołanie operacji. Treść jest sprawdzana także tutaj, bo mogła przyjść od agenta albo z paczki."""
    assert op.query is not None
    started, query = time.monotonic(), op.query
    if query.mode == "catalog":
        name = str(args.get(RESOURCE_ARG) or "")
        body: dict[str, Any] = (
            await describe(connector, conn, name)
            if name
            else await resources(
                connector, conn, str(args.get(SEARCH_ARG) or ""), query.max_rows, 0
            )
        )
    else:
        free = query.mode == "free"
        text = str(args[QUERY_ARG]) if free else query.text
        values = dict(args.get(VALUES_ARG) or {}) if free else _bound(op, args)
        body = await run_text(
            connector, conn, text, values, max_rows=query.max_rows, read_only=op.read_only
        )
    elapsed = int((time.monotonic() - started) * 1000)
    return CallResult(200, True, "application/json", body, elapsed)


async def run_text(
    connector: Any,
    conn: Connection,
    text: str,
    values: dict[str, Any],
    *,
    max_rows: int,
    read_only: bool,
) -> dict[str, Any]:
    found = check(connector, text)
    if not found["ok"]:
        raise _bad("Popraw zapytanie: " + "; ".join(_place(p) for p in found["problems"][:3]))
    if read_only and not found["read_only"]:
        raise _bad("To polecenie zmienia dane, a ta operacja tylko czyta.")
    if missing := [n for n in found["params"] if n not in values]:
        raise _bad(f"Podaj wartość parametru „{missing[0]}”.")
    if extra := sorted(set(values) - set(found["params"])):
        raise _bad(f"Zapytanie nie ma parametru „{extra[0]}”.")
    raw = await guarded(
        conn, connector.run(conn, text, values, max_rows=max_rows, read_only=read_only)
    )
    return _result(raw, max_rows)


async def resources(
    connector: Any, conn: Connection, q: str, limit: int, offset: int
) -> dict[str, Any]:
    raw = await guarded(conn, connector.resources(conn, q.strip()[:200], limit, offset))
    return {"items": plain(raw["items"]), "total": int(raw["total"])}


async def describe(connector: Any, conn: Connection, name: str) -> dict[str, Any]:
    raw = await guarded(conn, connector.describe(conn, name[:400]))
    columns = [
        {
            "name": str(c["name"]),
            "type": c["type"] if c.get("type") in COLUMN_TYPES else "text",
            "nullable": c.get("nullable") is not False,
        }
        for c in raw.get("columns") or []
    ]
    return {
        "resource": name,
        "columns": columns,
        "key": [str(k) for k in raw.get("key") or []],
        "writes": [w for w in WRITES if w in raw.get("writes", WRITES)],
    }


def closed_in_twin() -> None:
    """Baza to prawdziwy świat: bliźniak jej nie zna."""
    world.forbid("services.call", code=world.UNKNOWN)


# ---------------------------------------------------------------- wiersze (obiekty zewnętrzne)


async def select_rows(
    connector: Any,
    conn: Connection,
    source: dict[str, Any],
    *,
    columns: list[str],
    where: dict[str, Any] | None,
    order: list[tuple[str, bool]],
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    found = await guarded(
        conn,
        connector.select(
            conn, source, columns=columns, where=where, order=order, limit=limit, offset=offset
        ),
    )
    return [plain(r) for r in found["rows"]], int(found["total"])


async def aggregate_rows(
    connector: Any,
    conn: Connection,
    source: dict[str, Any],
    *,
    groups: list[dict[str, Any]],
    column: str | None,
    where: dict[str, Any] | None,
    limit: int,
) -> list[dict[str, Any]]:
    found = await guarded(
        conn,
        connector.aggregate(conn, source, groups=groups, column=column, where=where, limit=limit),
    )
    return [plain(r) for r in found]


async def write_row(
    connector: Any,
    conn: Connection,
    action: str,
    resource: str,
    *,
    key: dict[str, Any],
    values: dict[str, Any],
) -> dict[str, Any]:
    """``insert`` oddaje klucz nowego wiersza, ``update`` i ``delete`` liczbę zmienionych (``affected``)."""
    if action == "insert":
        done = await guarded(conn, connector.insert(conn, resource, key=list(key), values=values))
        return {str(k): plain(v) for k, v in done.items()}
    work = (
        connector.update(conn, resource, key=key, values=values)
        if action == "update"
        else connector.delete(conn, resource, key=key)
    )
    return {"affected": int(await guarded(conn, work))}
