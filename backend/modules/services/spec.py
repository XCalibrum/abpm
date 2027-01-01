# SPDX-License-Identifier: LicenseRef-ABPM
"""Opis operacji usługi: metoda, ścieżka, parametry ze schematem JSON (z importu, nie wpisywane).

Inaczej niż w xbpm (szablony ``{{ }}`` + mapowanie KMD) operację wywołuje agent przez narzędzie
MCP z argumentami JSON — dlatego operacja niesie gotowy JSON Schema wejścia (``input_schema``).
"""

from __future__ import annotations

import re
from typing import Any, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

OP_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
HEADER_NAME = re.compile(r"^[A-Za-z0-9-]{1,64}$")
FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "authorization"}
#: stałe nagłówki usługi i operacji: bez sekretów, te idą przez Poświadczenia
SECRET_HEADERS = {"proxy-authorization", "cookie"}
MAX_HEADERS = 20
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
#: środowiska usługi w kolejności od pierwszego testu do produkcji
Environment = Literal["test", "integration", "preproduction", "production"]
ENVIRONMENTS: tuple[str, ...] = get_args(Environment)
ENVIRONMENT_LABELS = {
    "test": "Testowe",
    "integration": "Integracyjne",
    "preproduction": "Preprodukcyjne",
    "production": "Produkcyjne",
}
#: metody, które tylko czytają
READ_METHODS = ("GET", "HEAD", "OPTIONS")
READ_PREFIXES = ("get", "list", "find", "search", "read", "query", "fetch", "check", "count")
BODY_ARG = "body"
#: argument klucza wiadomości operacji brokera (klucz Kafki, ``message_id`` RabbitMQ)
KEY_ARG = "key"
#: argument narzędzia agenta z pominięciem śladu (przy kolizji z parametrem operacji z podkreśleniem na początku)
FRESH_ARG = "fresh"
BROKER_PROTOCOLS = ("kafka", "amqp")
#: najdłuższe zapytanie operacji łącznika i najwięcej wierszy jednego wyniku
MAX_QUERY_CHARS = 50_000
MAX_QUERY_ROWS = 10_000
#: czy i jak da się cofnąć skutek operacji zapisu na zewnątrz (dziennik skutków A41)
#: najdłuższe czekanie w poczekalni (doba)
MAX_HOLD_MINUTES = 1440
EffectClass = Literal["reversible", "restorable", "compensable", "irreversible", "unknown"]


def environment_name(value: str) -> str:
    """Nazwa środowiska z klucza albo polskiej etykiety (``Testowe``), bez względu na wielkość liter.
    Nieznana wartość wraca bez zmian, żeby wywołanie zgłosiło ją po imieniu."""
    text = value.strip().lower()
    for key, label in ENVIRONMENT_LABELS.items():
        if text in (key, label.lower()):
            return key
    return value.strip()


def clean_headers(headers: dict[str, str]) -> dict[str, str]:
    """Stałe nagłówki żądania: poprawna nazwa, wartość w jednej linii, bez sekretów i nagłówków połączenia."""
    if len(headers) > MAX_HEADERS:
        raise ValueError(f"Najwyżej {MAX_HEADERS} nagłówków")
    out: dict[str, str] = {}
    seen: set[str] = set()
    for raw_name, value in headers.items():
        name = raw_name.strip()
        if not HEADER_NAME.fullmatch(name):
            raise ValueError(f"Nazwa nagłówka to litery, cyfry i myślniki: {name}")
        low = name.lower()
        if low in SECRET_HEADERS or low == "authorization":
            raise ValueError(f"Nagłówek {name} ustaw przez poświadczenie usługi")
        if low in FORBIDDEN_HEADERS:
            raise ValueError(f"Niedozwolony nagłówek: {name}")
        if low in seen:
            raise ValueError(f"Nagłówek {name} jest podany dwa razy")
        if len(value) > 1000 or not value.isascii() or "\r" in value or "\n" in value:
            raise ValueError(
                f"Wartość nagłówka {name}: jedna linia, bez polskich znaków, do 1000 znaków"
            )
        seen.add(low)
        out[name] = value.strip()
    return out


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def humanize(name: str) -> str:
    """Nazwa API po ludzku: ``customerNumber`` i ``customer_number`` dają „Customer number”."""
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    words = re.sub(r"[_\-.]+", " ", words).strip().lower()
    return (words[:1].upper() + words[1:])[:120] if words else name[:120]


def param_label(name: str, description: str, schema: dict[str, Any]) -> str:
    """Etykieta parametru: tytuł ze schematu (OpenAPI/WSDL), krótki opis (do 60 znaków, jedno zdanie) albo nazwa."""
    title = schema.get("title") if isinstance(schema, dict) else None
    if isinstance(title, str) and title.strip():
        return title.strip()[:120]
    short = description.strip().split("\n")[0].rstrip(".")
    if short and len(short) <= 60 and ". " not in short:
        return short
    return humanize(name)


class ParamDef(_Strict):
    #: nazwa API: tak idzie w wywołaniu i w specyfikacjach kroków, nie zmienia się
    name: str = Field(min_length=1, max_length=120)
    #: etykieta dla ludzi (puste = z tytułu schematu, krótkiego opisu albo z nazwy)
    label: str = Field(
        default="",
        max_length=120,
        description=(
            "Etykieta dla ludzi (np. Numer klienta). Pusta: z tytułu schematu, krótkiego opisu albo z nazwy. "
            "Wywołanie i kroki procesu używają name (nazwa API)."
        ),
    )
    #: ``bind``: wartość parametru zapytania (operacja ``query``)
    location: Literal["path", "query", "header", "bind"]
    required: bool = False
    description: str = Field(default="", max_length=1000)
    schema_: dict[str, Any] = Field(default_factory=lambda: {"type": "string"}, alias="schema")
    #: lista w zapytaniu: ``repeat`` = ``id=3&id=5``, ``csv`` = ``hourly=a,b`` (np. Open-Meteo)
    style: Literal["repeat", "csv"] = "repeat"
    #: wartość stała: zawsze wysyłana, agent jej nie widzi ani nie zmienia (np. ``models=dwd_icon_seamless``)
    fixed: Any | None = None

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _header_ok(self) -> Self:
        self.label = self.label.strip() or param_label(self.name, self.description, self.schema_)
        if self.location == "header" and (
            not HEADER_NAME.match(self.name) or self.name.lower() in FORBIDDEN_HEADERS
        ):
            raise ValueError(f"Niedozwolony nagłówek: {self.name}")
        if self.location == "path":
            self.required = True
        return self


class SoapDef(_Strict):
    operation: str = Field(min_length=1, max_length=200)
    namespace: str = Field(default="", max_length=500)
    action: str = Field(default="", max_length=500)
    version: Literal["1.1", "1.2"] = "1.1"


class MockExample(_Strict):
    """Nazwana odpowiedź trybu MOCK (np. ``sukces``, ``odrzucone``, ``błąd 500``). ``when_field`` i ``when_equals``
    tworzą regułę: przykład działa, gdy argument wywołania (ścieżka z kropkami, np. ``body.CaseType``) jest równy wartości."""

    name: str = Field(min_length=1, max_length=80)
    status: int = Field(default=200, ge=100, le=599)
    body: Any | None = None
    when_field: str = Field(default="", max_length=200)
    when_equals: str = Field(default="", max_length=500)


class BrokerDef(_Strict):
    """Dokąd operacja brokera wysyła wiadomość: temat Kafki albo exchange i routing key RabbitMQ (pusty exchange =
    domyślny, routing key to wtedy nazwa kolejki). ``key_field`` to ścieżka pola wiadomości (np. ``order.id``), z którego
    powstaje klucz, gdy agent go nie poda. ``headers`` to stałe nagłówki wiadomości."""

    topic: str = Field(default="", max_length=249)
    exchange: str = Field(default="", max_length=255)
    routing_key: str = Field(default="", max_length=255)
    key_field: str = Field(default="", max_length=200)
    headers: dict[str, str] = Field(default_factory=dict, max_length=20)


class QueryDef(_Strict):
    """Zapytanie usługi z łącznikiem (np. baza danych), w języku tego systemu."""

    mode: Literal["saved", "free", "catalog"] = Field(
        default="saved",
        description=(
            "saved: stałe zapytanie z text, free: treść podaje wywołujący w argumencie query, "
            "catalog: lista tabel i kolumn."
        ),
    )
    text: str = Field(
        default="",
        max_length=MAX_QUERY_CHARS,
        description=(
            "Treść zapytania. Wartości zmienne zapisuj jako parametry (w SQL :nazwa, w JSON i poleceniach "
            "{{nazwa}}), XBPM przekazuje je osobno, nie wkleja w treść."
        ),
    )
    max_rows: int = Field(default=200, ge=1, le=MAX_QUERY_ROWS, description="Najwięcej wierszy.")


class OperationDef(_Strict):
    """Operacja usługi = jedno narzędzie MCP agenta (A08). Protokoły ``kafka`` i ``amqp`` publikują wiadomość
    (treść = argument ``body`` zgodny z ``body_schema``) w miejscu z ``broker``, a ``query`` wykonuje zapytanie
    z ``query`` przez łącznik usługi."""

    title: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=2000)
    protocol: Literal["rest", "soap", "kafka", "amqp", "query"] = "rest"
    method: HttpMethod = "GET"
    #: stałe nagłówki żądania (nadpisują nagłówki usługi)
    headers: dict[str, str] = Field(default_factory=dict, max_length=MAX_HEADERS)
    path: str = Field(default="", max_length=2000)
    params: list[ParamDef] = Field(default_factory=list, max_length=100)
    body_schema: dict[str, Any] | None = None
    body_required: bool = False
    response_schema: dict[str, Any] | None = None
    response_example: Any | None = None
    error_schema: dict[str, Any] | None = None
    error_example: Any | None = None
    #: nazwane odpowiedzi MOCK; bez nich działa ``response_example``
    mock_examples: list[MockExample] = Field(default_factory=list, max_length=10)
    soap: SoapDef | None = None
    broker: BrokerDef | None = None
    query: QueryDef | None = None
    #: operacja tylko czyta dane — agent może jej używać bez osobnej zgody (A10)
    read_only: bool = False
    effect_class: EffectClass = Field(
        default="unknown",
        description=(
            "Skutek operacji zapisu: reversible (cofa go operacja odwrotna), restorable (da się przywrócić stan "
            "sprzed zmiany), compensable (zostaje działanie wyrównujące, np. korekta), irreversible (nie da się "
            "cofnąć), unknown (nieustalony). Bez znaczenia przy read_only."
        ),
    )
    #: ślady odczytu (A44): 0 = wyłączone, każde pytanie idzie do usługi
    fresh_seconds: int = Field(
        default=0,
        ge=0,
        le=3600,
        description=(
            "Ważność odczytu w sekundach (tylko read_only, 0 = wyłączone). W tym czasie to samo pytanie innego "
            "agenta tego samego właściciela dostaje wcześniejszy wynik ze znacznikiem czasu."
        ),
    )
    #: poczekalnia (A41): 0 = wyłączona, operacja wychodzi od razu
    hold_minutes: int = Field(
        default=0,
        ge=0,
        le=MAX_HOLD_MINUTES,
        description=(
            "Poczekalnia w minutach (tylko effect_class irreversible, 0 = wyłączona). Wywołanie z przebiegu czeka tyle "
            "przed wysłaniem i człowiek może je w tym czasie zatrzymać. Krok procesu czeka na wynik, a agent dostaje "
            "od razu odpowiedź, że operacja czeka. Krok ze skip_hold wysyła od razu."
        ),
    )
    #: poprawki zgadywanych argumentów sterujących (bariera na obce dane)
    control: dict[str, bool] = Field(
        default_factory=dict,
        max_length=200,
        description=(
            "Poprawki argumentów sterujących (ścieżka np. to albo body.account: true = steruje, false = zwykła treść). "
            "Argument sterujący decyduje, dokąd idą dane i na czym operacja działa. Bez wpisu XBPM zgaduje z nazwy. "
            "Wartość spoza firmy w takim argumencie wymaga w trybie blokady zgody człowieka. Zmienia to tylko człowiek."
        ),
    )
    enabled: bool = True

    def holds(self) -> bool:
        """Czy wywołanie z przebiegu trafia do poczekalni."""
        return self.hold_minutes > 0 and self.effect_class == "irreversible" and not self.read_only

    def fresh_arg(self) -> str | None:
        """Nazwa argumentu narzędzia, który wymusza pytanie do źródła. ``None``, gdy operacja nie zostawia śladów."""
        if not self.read_only or not self.fresh_seconds or self.protocol in BROKER_PROTOCOLS:
            return None
        name = FRESH_ARG
        while any(p.name == name for p in self.params):
            name = f"_{name}"
        return name

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if "://" in self.path or self.path.startswith("//"):
            raise ValueError("Ścieżka operacji musi być względna względem adresu usługi")
        names = [p.name for p in self.params]
        if len(names) != len(set(names)) or (BODY_ARG in names and self.body_schema is not None):
            raise ValueError("Nazwy parametrów operacji muszą być unikalne")
        missing = [
            n for n in re.findall(r"\{([^}]+)\}", self.path) if n not in names
        ]  # każdy fragment {x} ścieżki musi mieć parametr
        if missing:
            raise ValueError(f"Brak parametru ścieżki: {missing[0]}")
        labels = [m.name for m in self.mock_examples]
        if len(labels) != len(set(labels)):
            raise ValueError("Nazwy przykładów MOCK muszą być unikalne")
        if self.protocol == "soap" and self.soap is None:
            raise ValueError("Operacja SOAP wymaga opisu koperty")
        self.headers = clean_headers(self.headers)
        if self.protocol in BROKER_PROTOCOLS:
            if self.broker is None:
                raise ValueError("Operacja publikacji wymaga tematu albo exchange")
            if self.protocol == "kafka" and not self.broker.topic.strip():
                raise ValueError("Podaj temat")
            if self.protocol == "amqp" and not (
                self.broker.exchange.strip() or self.broker.routing_key.strip()
            ):
                raise ValueError("Podaj exchange albo kolejkę (routing key)")
            if self.path or self.params:
                raise ValueError("Operacja publikacji nie ma ścieżki ani parametrów")
            if any(not HEADER_NAME.fullmatch(h) for h in self.broker.headers):
                raise ValueError("Nazwa nagłówka: litery, cyfry i myślniki")
            self.body_required = True
            self.read_only = False
        if (self.protocol == "query") != (self.query is not None):
            raise ValueError("Treść zapytania (query) ma tylko operacja z protokołem query")
        if any((p.location == "bind") != (self.protocol == "query") for p in self.params):
            raise ValueError("Parametry zapytania mają miejsce bind, a pozostałych operacji inne")
        return self

    def _query_schema(self, query: QueryDef) -> dict[str, Any]:
        """Argumenty zapytania podawanego przy wywołaniu i listy tabel."""
        if query.mode == "catalog":
            return {
                "type": "object",
                "properties": {
                    "search": {"type": "string", "description": "Fragment nazwy tabeli."},
                    "resource": {
                        "type": "string",
                        "description": "Nazwa tabeli z listy: odpowiedź to wtedy jej kolumny i klucz.",
                    },
                },
            }
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Treść w języku tego systemu."},
                "params": {
                    "type": "object",
                    "description": 'Wartości parametrów użytych w treści, np. {"miasto": "Kraków"}.',
                },
            },
            "required": ["query"],
        }

    def input_schema(self) -> dict[str, Any]:
        """JSON Schema argumentów narzędzia (parametry + ``body``)."""
        if self.query is not None and self.query.mode != "saved":
            return self._query_schema(self.query)
        props: dict[str, Any] = {}
        required: list[str] = []
        for p in self.params:
            if p.fixed is not None:
                continue
            schema = dict(p.schema_)
            # etykieta w opisie argumentu narzędzia MCP, żeby agent łączył go z nazwą z formularzy
            text = schema.get("description") or p.description
            if p.label and p.label != p.name and p.label not in str(text or ""):
                text = f"{p.label}. {text}" if text else p.label
            if text:
                schema["description"] = text
            props[p.name] = schema
            if p.required:
                required.append(p.name)
        if self.protocol in BROKER_PROTOCOLS:
            props[BODY_ARG] = {
                **(self.body_schema or {"type": "object"}),
                "description": "Treść wiadomości (JSON).",
            }
            required.append(BODY_ARG)
            props[KEY_ARG] = {
                "type": "string",
                "maxLength": 200,
                "description": (
                    "Klucz wiadomości (w temacie klucz partycji, w kolejce message_id). "
                    "Opcjonalny, ta sama wartość pozwala odbiorcy pominąć powtórkę."
                ),
            }
        elif self.body_schema is not None:
            props[BODY_ARG] = self.body_schema
            if self.body_required:
                required.append(BODY_ARG)
        out: dict[str, Any] = {"type": "object", "properties": props}
        if required:
            out["required"] = required
        return out


def guess_read_only(method: str, name: str, protocol: str = "rest") -> bool:
    if protocol == "rest":
        return method in READ_METHODS
    return name.lower().startswith(READ_PREFIXES)
