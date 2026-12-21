# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog pakietów MCP: lista z wyszukiwaniem, szczegóły, instalacja, import i eksport.

Pakiet to opis gotowej integracji: transport serwera MCP, wymagane poświadczenia i przewodnik ich ustawiania.
Dokument pakietu (``abpm.mcp-package/1``) niesie wyłącznie konfigurację i metadane, nigdy wartości sekretów.
Instalacja tworzy zwykły serwer MCP i zostawia go tylko wtedy, gdy wykrycie narzędzi się powiedzie.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.outbound import OutboundDenied, OutboundPolicy
from modules import audit
from modules.identity import Principal
from modules.mcp_gateway import external, package_data
from modules.mcp_gateway.models import McpPackage, McpServer
from modules.services import ServiceGateway

PACKAGE_FORMAT = "abpm.mcp-package/1"
CATALOG_FORMAT = "abpm.mcp-catalog/1"
MAX_ICON_BYTES = 64 * 1024
ICON_TYPES = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/webp": b"RIFF",
    "image/jpeg": b"\xff\xd8\xff",
}
#: wartości wyglądające na klucze i tokeny: nie mogą wejść do pakietu (ani przy imporcie, ani w katalogu)
SECRET_LIKE = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|rk_(live|test)_[A-Za-z0-9]{16,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.)"
)
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,78}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EnvVar(_Strict):
    name: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    label: str = Field(max_length=120)
    required: bool = True


class Transport(_Strict):
    kind: Literal["stdio", "http"]
    command: str | None = Field(default=None, max_length=500)
    args: list[str] = Field(default_factory=list, max_length=40)
    url: str | None = Field(default=None, max_length=2000)
    env: list[EnvVar] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def _complete(self) -> Transport:
        if self.kind == "stdio" and not (self.command or "").strip():
            raise ValueError("Transport stdio wymaga polecenia.")
        if self.kind == "http" and not (self.url or "").strip():
            raise ValueError("Transport http wymaga adresu.")
        return self


class Icon(_Strict):
    kind: Literal["monogram", "image"]
    text: str | None = Field(default=None, max_length=3)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    media_type: str | None = None
    data: str | None = None

    @model_validator(mode="after")
    def _valid(self) -> Icon:
        if self.kind == "monogram":
            if not self.text:
                raise ValueError("Ikona znakowa wymaga tekstu.")
            return self
        if self.media_type not in ICON_TYPES:
            raise ValueError("Ikona: dozwolone PNG, WebP albo JPEG.")
        try:
            raw = base64.b64decode(self.data or "", validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Ikona: dane nie są poprawnym base64.") from exc
        if not raw or len(raw) > MAX_ICON_BYTES:
            raise ValueError("Ikona: od 1 bajtu do 64 KB.")
        if not raw.startswith(ICON_TYPES[self.media_type]):
            raise ValueError("Ikona: zawartość nie zgadza się z deklarowanym typem.")
        return self


class Credential(_Strict):
    kind: str = Field(max_length=32)


class GuideField(_Strict):
    name: str = Field(max_length=60)
    label: str = Field(max_length=120)
    where: str = Field(default="", max_length=300)


class Guide(_Strict):
    name: str = Field(max_length=160)
    summary: str = Field(max_length=600)
    steps: list[str] = Field(default_factory=list, max_length=30)
    credential_fields: list[GuideField] = Field(default_factory=list, max_length=20)
    oauth: dict[str, Any] | None = None
    provider_setup: str | None = Field(default=None, max_length=500)
    verification: list[str] = Field(default_factory=list, max_length=10)
    common_errors: list[str] = Field(default_factory=list, max_length=20)


class Source(_Strict):
    url: str | None = Field(default=None, max_length=500)
    list_url: str | None = Field(default=None, max_length=500)
    checked_at: str | None = Field(default=None, max_length=10)
    verified_at: str | None = Field(default=None, max_length=10)


class PackageDoc(_Strict):
    slug: str
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(max_length=80)
    description: str = Field(default="", max_length=1000)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    group: str = Field(max_length=32)
    icon: Icon | None = None
    transport: Transport | None = None
    credential: Credential
    guide: Guide
    readiness: Literal["ready", "catalog"] = "catalog"
    min_version: str | None = Field(default=None, pattern=r"^\d+\.\d+\.\d+$")
    source: Source = Field(default_factory=Source)

    @field_validator("slug")
    @classmethod
    def _slug(cls, value: str) -> str:
        if not SLUG.match(value):
            raise ValueError("Slug: małe litery, cyfry i myślniki, od 2 do 79 znaków.")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> PackageDoc:
        if self.readiness == "ready" and self.transport is None:
            raise ValueError("Pakiet gotowy do instalacji wymaga transportu.")
        if self.credential.kind not in package_data.AUTH:
            raise ValueError(f"Nieznany rodzaj poświadczenia: {self.credential.kind}.")
        return self


def _walk_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _walk_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_strings(item)


def parse_doc(raw: Any) -> dict[str, Any]:
    """Waliduje dokument pakietu. Odrzuca nieznane pola (np. ``value``) i teksty podobne do sekretów."""
    if not isinstance(raw, dict):
        raise ValidationFailed(
            "Pakiet musi być obiektem JSON.", [Issue("mcp.package", "Zły format.")]
        )
    for text in _walk_strings(raw):
        if SECRET_LIKE.search(text):
            raise ValidationFailed(
                "Pakiet zawiera wartość podobną do sekretu. Usuń ją i użyj poświadczenia z sejfu.",
                [Issue("mcp.package_secret", "W pakiecie nie ma miejsca na sekrety.")],
            )
    try:
        return PackageDoc.model_validate(raw).model_dump(mode="json")
    except ValidationError as exc:
        issues = [
            Issue(
                "mcp.package",
                e["msg"].removeprefix("Value error, "),
                ".".join(str(p) for p in e["loc"]),
            )
            for e in exc.errors()[:20]
        ]
        raise ValidationFailed("Pakiet ma błędy. Popraw je i spróbuj ponownie.", issues) from exc


# ---------------------------------------------------------------- dane wbudowane


def package_slug(name: str) -> str:
    ascii_text = (
        unicodedata.normalize("NFKD", name.replace("ł", "l").replace("Ł", "L"))
        .encode("ascii", "ignore")
        .decode()
    )
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-") or "x"


def _color(slug: str) -> str:
    h = sum(ord(c) * (i + 3) for i, c in enumerate(slug)) % 360
    # stały odcień z nazwy, jasność dobrana pod biały tekst (kontrast co najmniej 4,5:1)
    s, light = 0.55, 0.33
    c = (1 - abs(2 * light - 1)) * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = light - c / 2
    r, g, b = [(c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x)][h // 60]
    return "#{:02x}{:02x}{:02x}".format(*(round((v + m) * 255) for v in (r, g, b)))


def monogram(name: str, slug: str) -> dict[str, Any]:
    words = [w for w in re.split(r"[\s.]+", name) if w]
    text = "".join(w[0] for w in words[:2]).upper() if len(words) > 1 else name[:2].upper()
    return {"kind": "monogram", "text": text[:3], "color": _color(slug)}


_COMMON_ERRORS: dict[str, list[str]] = {
    "api_key": [
        "Błąd 401: klucz jest błędny, wygasł albo został cofnięty. Utwórz nowy i zapisz go w poświadczeniu."
    ],
    "bearer": [
        "Błąd 401: token jest błędny albo wygasł. Utwórz nowy token.",
        "Błąd 403: token nie ma potrzebnego zakresu. Dodaj zakres i utwórz token ponownie.",
    ],
    "basic": [
        "Błąd 401: sprawdź użytkownika, hasło i to, czy konto techniczne nie jest zablokowane."
    ],
    "oauth2": [
        "Błąd redirect_uri_mismatch: adres zwrotny w konsoli dostawcy różni się od adresu XBPM.",
        "Błąd invalid_grant: token odświeżania wygasł albo został cofnięty. Zaloguj się ponownie.",
        "Błąd access_denied: użytkownik nie jest dodany do aplikacji w trybie testowym.",
    ],
    "private_key": [
        "Błąd uwierzytelnienia: klucz jest niepełny albo konto serwisowe nie ma potrzebnej roli."
    ],
    "connection_string": [
        "Brak połączenia: sprawdź adres, port, zaporę i uprawnienia użytkownika bazy."
    ],
    "user_password": ["Błąd logowania: sprawdź użytkownika, hasło, adres i port serwera."],
    "header_token": ["Błąd 401: sprawdź nazwę nagłówka i wartość tokenu."],
    "none": [],
}


def _oauth(slug: str, kind: str) -> dict[str, Any] | None:
    if kind != "oauth2":
        return None
    google = slug in package_data.GOOGLE_SCOPES
    return {
        "scopes": package_data.GOOGLE_SCOPES.get(slug, []),
        "scopes_note": ""
        if google
        else "Zakresy wybierz według dokumentacji dostawcy, możliwie najwęższe.",
        "consent_screen": (
            "Skonfiguruj ekran zgody OAuth w projekcie Google Cloud. Dla konta Google Workspace wybierz typ "
            "wewnętrzny, dla zwykłych kont typ zewnętrzny z listą użytkowników testowych."
            if google
            else "Skonfiguruj ekran zgody w konsoli dewelopera dostawcy."
        ),
        "account": (
            "Konto Google użytkownika albo konto Google Workspace organizacji."
            if google
            else "Konto użytkownika u dostawcy."
        ),
        "domain_limits": (
            "Administrator Workspace może ograniczyć aplikacje spoza domeny. Poproś o zaufanie dla identyfikatora klienta."
            if google
            else ""
        ),
        "refresh": (
            "XBPM przechowuje token odświeżania w sejfie i sam odnawia token dostępu. W trybie testowym Google "
            "token odświeżania wygasa po 7 dniach, więc przed użyciem produkcyjnym opublikuj aplikację."
            if google
            else "XBPM przechowuje token odświeżania w sejfie i odnawia token dostępu."
        ),
        "registration": [
            "Nazwa aplikacji",
            "Adres e-mail wsparcia",
            "Adres zwrotny XBPM",
            "Lista zakresów",
        ],
    }


def _guide(slug: str, name: str, kind: str, transport: dict[str, Any] | None) -> dict[str, Any]:
    auth = package_data.AUTH[kind]
    steps = list(auth["steps"])
    fields = [{"name": n, "label": label, "where": where} for n, label, where in auth["fields"]]
    if transport and transport.get("env"):
        # wartości wpisuje się w formularzu instalacji, bez osobnego poświadczenia
        steps = [
            "Zdobądź wartości wymienione niżej. Przy każdej jest opis, gdzie ją znaleźć.",
            "Wpisz je w polach sekcji „Instalacja” na tej stronie. Nie tworzysz osobnego poświadczenia.",
        ]
        if transport.get("kind") == "stdio":
            steps.append("Włącz zatwierdzenie polecenia, które XBPM uruchomi na serwerze.")
        steps.append("Kliknij „Zainstaluj”. Instalacja uda się, gdy wykrycie narzędzi zadziała.")
        fields = [
            {
                "name": e["name"],
                "label": e["label"] + ("" if e["required"] else " (opcjonalne)"),
                "where": package_data.ENV_HINTS.get(
                    e["name"], "Wartość znajdziesz w panelu dostawcy."
                ),
            }
            for e in transport["env"]
        ]
    note = package_data.TRANSPORTS.get(slug, {}).get("scopes")
    if transport and transport.get("env"):
        summary = f"Dostęp do aplikacji {name}: wartości wpisywane przy instalacji."
    else:
        label = auth["label"]
        summary = f"Dostęp do aplikacji {name}: {label if label[:2].isupper() else label.lower()}."
    if note:
        summary += f"\nUwaga: {note}"
    return {
        "name": f"Dostęp do {name}",
        "summary": summary,
        "steps": steps,
        "credential_fields": fields,
        "oauth": _oauth(slug, kind),
        "provider_setup": package_data.PROVIDER_SETUP.get(slug),
        "verification": [
            "Po instalacji XBPM wykrywa narzędzia serwera. Lista narzędzi na karcie pakietu potwierdza połączenie.",
            "Wywołaj jedno narzędzie tylko do odczytu i sprawdź wynik.",
        ],
        "common_errors": _COMMON_ERRORS.get(kind, []),
    }


def _builtin_doc(name: str, provider: str, group: str, kind: str) -> dict[str, Any]:
    slug = package_slug(name)
    spec = package_data.TRANSPORTS.get(slug)
    transport: dict[str, Any] | None = None
    if spec:
        transport = {
            "kind": spec["kind"],
            "command": spec.get("command"),
            "args": list(spec.get("args", [])),
            "url": spec.get("url"),
            "env": [
                {"name": n, "label": label, "required": req}
                for n, label, req in spec.get("env", [])
            ],
        }
        if spec["kind"] == "http":
            kind = spec["credential"]
    if transport and transport["kind"] == "stdio":
        description = (
            f"Połączenie z aplikacją {name} przez serwer MCP uruchamiany na serwerze XBPM."
        )
    elif transport:
        description = f"Połączenie z aplikacją {name} przez zdalny serwer MCP dostawcy."
    else:
        description = (
            f"Połączenie z aplikacją {name}. Podaj adres serwera MCP i wybierz poświadczenie."
        )
    return {
        "slug": slug,
        "name": name,
        "provider": provider,
        "description": description,
        "version": "0.1.0",
        "group": group,
        "icon": monogram(name, slug),
        "transport": transport,
        "credential": {"kind": kind},
        "guide": _guide(slug, name, kind, transport),
        "readiness": "ready" if transport else "catalog",
        "min_version": None,
        "source": {
            "url": spec["source"] if spec else None,
            "list_url": None,
            "checked_at": package_data.LIST_CHECKED,
            "verified_at": package_data.VERIFIED.get(slug),
        },
    }


def builtin_docs() -> list[dict[str, Any]]:
    return [_builtin_doc(*row) for row in package_data.APPS]


_BUILTIN: dict[str, dict[str, Any]] | None = None


def builtin() -> dict[str, dict[str, Any]]:
    global _BUILTIN
    if _BUILTIN is None:
        _BUILTIN = {d["slug"]: d for d in builtin_docs()}
    return _BUILTIN


# ---------------------------------------------------------------- widoki i lista


def _letter(name: str) -> str:
    first = unicodedata.normalize("NFKD", name.strip()[:1].replace("ł", "l").replace("Ł", "L"))
    first = first.encode("ascii", "ignore").decode().upper()
    return first if first.isalpha() else "#"


async def _all_docs(s: AsyncSession) -> list[dict[str, Any]]:
    docs = dict(builtin())
    for row in await s.scalars(select(McpPackage)):
        docs.setdefault(row.slug, {**row.doc, "slug": row.slug})
    return list(docs.values())


async def _installs(s: AsyncSession) -> dict[str, list[McpServer]]:
    out: dict[str, list[McpServer]] = {}
    for srv in await s.scalars(select(McpServer).where(McpServer.package_slug.is_not(None))):
        out.setdefault(srv.package_slug or "", []).append(srv)
    return out


def view(doc: dict[str, Any], installed: list[McpServer], *, full: bool = False) -> dict[str, Any]:
    transport = doc.get("transport")
    tools = max((len(x.tools) for x in installed), default=None)
    out: dict[str, Any] = {
        "slug": doc["slug"],
        "name": doc["name"],
        "provider": doc["provider"],
        "description": doc.get("description", ""),
        "version": doc["version"],
        "group": doc["group"],
        "group_label": package_data.GROUPS.get(doc["group"], doc["group"]),
        "icon": doc.get("icon") or monogram(doc["name"], doc["slug"]),
        "transport": transport["kind"] if transport else None,
        "credential_kind": doc["credential"]["kind"],
        "credential_label": package_data.AUTH[doc["credential"]["kind"]]["label"],
        "readiness": doc["readiness"],
        "tools_count": tools,
        "builtin": doc["slug"] in builtin(),
        "installed": [
            {"server_id": x.id, "name": x.name, "tools": len(x.tools), "error": x.last_error}
            for x in installed
        ],
        "source": doc.get("source", {}),
        "min_version": doc.get("min_version"),
    }
    if full:
        out["config"] = transport
        out["guide"] = doc["guide"]
    return out


SORTS = {"name", "provider", "group", "readiness"}


async def list_packages(
    s: AsyncSession,
    *,
    q: str = "",
    letter: str = "",
    group: str = "",
    provider: str = "",
    credential_kind: str = "",
    readiness: str = "",
    installed: str = "",
    sort: str = "name",
    desc: bool = False,
    limit: int = 24,
    offset: int = 0,
    only_slugs: list[str] | None = None,
) -> dict[str, Any]:
    docs, installs = await _all_docs(s), await _installs(s)
    needle = q.strip().lower()
    rows = []
    for d in docs:
        if only_slugs is not None and d["slug"] not in only_slugs:
            continue
        if needle and needle not in f"{d['name']} {d['provider']} {d['slug']}".lower():
            continue
        if group and d["group"] != group:
            continue
        if provider and d["provider"].lower() != provider.lower():
            continue
        if credential_kind and d["credential"]["kind"] != credential_kind:
            continue
        if readiness and d["readiness"] != readiness:
            continue
        is_in = bool(installs.get(d["slug"]))
        if (installed == "yes" and not is_in) or (installed == "no" and is_in):
            continue
        rows.append(d)
    letters: dict[str, int] = {}
    for d in rows:
        letters[_letter(d["name"])] = letters.get(_letter(d["name"]), 0) + 1
    if letter:
        rows = [d for d in rows if _letter(d["name"]) == letter.upper()[:1]]
    key = sort if sort in SORTS else "name"
    rows.sort(key=lambda d: (str(d[key]).lower(), d["name"].lower()), reverse=desc)
    page = rows[offset : offset + limit]
    return {
        "items": [view(d, installs.get(d["slug"], [])) for d in page],
        "total": len(rows),
        "letters": dict(sorted(letters.items())),
        "providers": sorted({d["provider"] for d in docs}),
        "groups": package_data.GROUPS,
        "credential_kinds": {k: v["label"] for k, v in package_data.AUTH.items()},
    }


async def get_doc(s: AsyncSession, slug: str) -> dict[str, Any]:
    if slug in builtin():
        return builtin()[slug]
    row = await s.scalar(select(McpPackage).where(McpPackage.slug == slug))
    if row is None:
        raise NotFound("pakiet MCP", slug)
    return {**row.doc, "slug": row.slug}


async def get_view(s: AsyncSession, slug: str) -> dict[str, Any]:
    doc = await get_doc(s, slug)
    return view(doc, (await _installs(s)).get(slug, []), full=True)


# ---------------------------------------------------------------- instalacja


def _precheck(url: str, policy: OutboundPolicy) -> None:
    try:
        replace(policy, allow_loopback=True).precheck(url)
    except OutboundDenied as exc:
        raise ValidationFailed(
            "Adres pakietu jest zablokowany.",
            [Issue("mcp.url", f"Adres jest zablokowany: {exc.message}", "url")],
        ) from exc


async def install(
    s: AsyncSession,
    actor: Principal,
    slug: str,
    *,
    gateway: ServiceGateway,
    name: str | None = None,
    env: dict[str, str] | None = None,
    credential_id: str | None = None,
    confirm_commands: bool = False,
    url: str | None = None,
) -> dict[str, Any]:
    """Tworzy serwer MCP z pakietu i wykrywa narzędzia. Przy błędzie wykrycia nic nie zostaje zapisane.

    Pakiet bez zweryfikowanego transportu (``catalog``) instaluje się z adresem serwera podanym przez
    użytkownika (HTTP z tokenem z sejfu). O powodzeniu decyduje wykrycie narzędzi (``tools/list``).
    """
    doc = await get_doc(s, slug)
    transport = doc.get("transport")
    if not transport:
        address = (url or "").strip()
        if not address:
            raise ValidationFailed(
                "Podaj adres serwera MCP tej aplikacji.",
                [Issue("mcp.url", "Podaj adres serwera MCP.", "url")],
            )
        if not re.match(r"^https?://[^\s]+$", address):
            raise ValidationFailed(
                "Adres serwera MCP jest nieprawidłowy.",
                [Issue("mcp.url", "Adres musi zaczynać się od http:// lub https://.", "url")],
            )
        transport = {"kind": "http", "command": None, "args": [], "url": address, "env": []}
    env = {k: v for k, v in (env or {}).items() if v}
    known = {e["name"]: e for e in transport["env"]}
    issues = [
        Issue("mcp.env", f"Nieznana zmienna: {k}.", f"env.{k}") for k in env if k not in known
    ]
    issues += [
        Issue("mcp.env_required", f"Uzupełnij: {e['label']}.", f"env.{n}")
        for n, e in known.items()
        if e["required"] and n not in env
    ]
    if transport["kind"] == "http" and doc["credential"]["kind"] != "none" and not credential_id:
        issues.append(Issue("mcp.credential", "Wybierz poświadczenie z sejfu.", "credential_id"))
    if issues:
        raise ValidationFailed("Uzupełnij dane potrzebne do instalacji pakietu.", issues)
    if transport["kind"] == "stdio" and not confirm_commands:
        raise ValidationFailed(
            "Zatwierdź polecenie, które XBPM uruchomi na serwerze.",
            [
                Issue(
                    "mcp.confirm_commands",
                    f"Polecenie: {transport['command']} {' '.join(transport['args'])}",
                    "confirm_commands",
                )
            ],
        )
    if transport["kind"] == "http":
        _precheck(transport["url"], gateway.http.policy)
    server = await external.create(
        s,
        actor,
        name=(name or doc["name"]).strip(),
        transport=transport["kind"],
        command=transport.get("command"),
        args=list(transport.get("args") or []),
        env=env,
        url=transport.get("url"),
        credential_id=credential_id,
    )
    server.package_slug, server.package_version = slug, doc["version"]
    # zapis przed wykryciem: odczyt poświadczenia przy połączeniu używa osobnej sesji (blokada zapisu w SQLite)
    await s.commit()
    await external.discover(s, server, gateway=gateway)
    if server.last_error:
        reason = server.last_error
        await s.delete(server)
        audit.record(
            s,
            action="mcp_package.install",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="mcp_package",
            target_id=slug,
            outcome="failure",
            data={"error": reason},
        )
        await s.commit()
        raise DomainError(
            "mcp.package_discovery_failed",
            f"Nie udało się wykryć narzędzi serwera: {reason} Pakiet nie został zainstalowany.",
        )
    audit.record(
        s,
        action="mcp_package.install",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_package",
        target_id=slug,
        data={"server_id": server.id, "version": doc["version"], "tools": len(server.tools)},
    )
    return external.to_dict(server)


async def uninstall(s: AsyncSession, actor: Principal, slug: str) -> int:
    """Usuwa serwery MCP powstałe z pakietu. Poświadczenia zostają w sejfie."""
    rows = (await _installs(s)).get(slug, [])
    if not rows:
        raise NotFound("zainstalowany pakiet MCP", slug)
    for srv in rows:
        await external.delete(s, srv.id, actor)
    audit.record(
        s,
        action="mcp_package.uninstall",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_package",
        target_id=slug,
        data={"servers": len(rows)},
    )
    return len(rows)


# ---------------------------------------------------------------- eksport i import


async def export_package(s: AsyncSession, slug: str) -> dict[str, Any]:
    return {"format": PACKAGE_FORMAT, "package": await get_doc(s, slug)}


async def export_catalog(s: AsyncSession) -> dict[str, Any]:
    return {
        "format": CATALOG_FORMAT,
        "packages": sorted(await _all_docs(s), key=lambda d: d["name"].lower()),
    }


def load_file(raw: Any) -> list[dict[str, Any]]:
    """Dokumenty z pliku pojedynczego pakietu albo katalogu (po walidacji, bez zapisu)."""
    if not isinstance(raw, dict):
        raise ValidationFailed(
            "Plik pakietu musi być obiektem JSON.", [Issue("mcp.package", "Zły format.")]
        )
    if raw.get("format") == PACKAGE_FORMAT:
        return [parse_doc(raw.get("package"))]
    if raw.get("format") == CATALOG_FORMAT and isinstance(raw.get("packages"), list):
        if len(raw["packages"]) > 500:
            raise ValidationFailed(
                "Katalog ma za dużo pakietów.", [Issue("mcp.package", "Najwyżej 500.")]
            )
        return [parse_doc(x) for x in raw["packages"]]
    raise ValidationFailed(
        "Nieznany format pliku. Oczekiwano abpm.mcp-package/1 albo abpm.mcp-catalog/1.",
        [Issue("mcp.package_format", "Nieznany format.")],
    )


async def import_preview(s: AsyncSession, raw: Any, policy: OutboundPolicy) -> dict[str, Any]:
    """Podgląd: nic nie zapisuje, niczego nie uruchamia i nie łączy się z siecią."""
    docs = load_file(raw)
    existing = {d["slug"]: d for d in await _all_docs(s)}
    items = []
    for d in docs:
        error = None
        if d["transport"] and d["transport"]["kind"] == "http":
            try:
                _precheck(d["transport"]["url"], policy)
            except ValidationFailed as exc:
                error = exc.issues[0].message
        items.append(
            {
                "slug": d["slug"],
                "name": d["name"],
                "version": d["version"],
                "transport": d["transport"]["kind"] if d["transport"] else None,
                "command": (
                    f"{d['transport']['command']} {' '.join(d['transport']['args'])}"
                    if d["transport"] and d["transport"]["kind"] == "stdio"
                    else None
                ),
                "collision": (
                    None
                    if d["slug"] not in existing
                    else "builtin"
                    if d["slug"] in builtin()
                    else "custom"
                ),
                "error": error,
            }
        )
    return {"items": items}


async def import_apply(
    s: AsyncSession,
    actor: Principal,
    raw: Any,
    policy: OutboundPolicy,
    *,
    on_conflict: str = "skip",
) -> dict[str, Any]:
    """Zapisuje pakiety. Kolizja slugu jest rozstrzygana przed zapisem: ``skip`` albo ``rename`` (sufiks)."""
    if on_conflict not in ("skip", "rename"):
        raise ValidationFailed(
            "Wybierz: pomiń albo zmień nazwę.", [Issue("mcp.on_conflict", "Nieznana akcja.")]
        )
    preview = await import_preview(s, raw, policy)
    docs = {d["slug"]: d for d in load_file(raw)}
    taken = {d["slug"] for d in await _all_docs(s)}
    results = []
    for item in preview["items"]:
        doc = dict(docs[item["slug"]])
        if item["error"]:
            results.append({"slug": item["slug"], "result": "failed", "reason": item["error"]})
            continue
        if item["collision"]:
            if on_conflict == "skip":
                results.append(
                    {
                        "slug": item["slug"],
                        "result": "skipped",
                        "reason": "Pakiet o tym adresie już istnieje.",
                    }
                )
                continue
            n = 2
            while f"{item['slug']}-{n}"[:79] in taken:
                n += 1
            doc["slug"] = f"{item['slug']}-{n}"[:79]
        taken.add(doc["slug"])
        s.add(McpPackage(slug=doc["slug"], doc=doc, owner_id=actor.user_id))
        audit.record(
            s,
            action="mcp_package.import",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="mcp_package",
            target_id=doc["slug"],
            data={"name": doc["name"], "version": doc["version"]},
        )
        results.append({"slug": doc["slug"], "result": "created"})
    await s.flush()
    return {"items": results}


# ---------------------------------------------------------------- paczki agentów (odczyt)


def agent_packages() -> list[dict[str, Any]]:
    return package_data.AGENT_PACKAGES


async def agent_package_plan(s: AsyncSession, slug: str) -> dict[str, Any]:
    """Co trzeba, by utworzyć agenta z paczki: specyfikacja i identyfikatory zainstalowanych serwerów MCP.

    Błąd, gdy któryś serwer paczki nie jest zainstalowany (instaluje się go osobno, z poświadczeniem).
    """
    spec = next((p for p in agent_packages() if p["slug"] == slug), None)
    if spec is None:
        raise NotFound("paczka agenta", slug)
    installs = await _installs(s)
    ids: list[str] = []
    missing: list[str] = []
    docs = {d["slug"]: d for d in await _all_docs(s)}
    for mcp_slug in spec["mcp"]:
        found = installs.get(mcp_slug)
        if found:
            ids.append(found[0].id)
        else:
            missing.append(docs[mcp_slug]["name"] if mcp_slug in docs else mcp_slug)
    if missing:
        raise ValidationFailed(
            "Najpierw zainstaluj serwery MCP tej paczki: " + ", ".join(missing) + ".",
            [Issue("mcp.agent_package_missing", "Brak zainstalowanego serwera MCP.", "mcp")],
        )
    return {"spec": {k: v for k, v in spec.items() if k != "mcp"}, "server_ids": ids}


async def agent_package_view(s: AsyncSession, slug: str) -> dict[str, Any]:
    spec = next((p for p in agent_packages() if p["slug"] == slug), None)
    if spec is None:
        raise NotFound("paczka agenta", slug)
    docs = {d["slug"]: d for d in await _all_docs(s)}
    installs = await _installs(s)
    servers = []
    for mcp_slug in spec["mcp"]:
        d = docs.get(mcp_slug)
        servers.append(
            {
                "slug": mcp_slug,
                "name": d["name"] if d else mcp_slug,
                "readiness": d["readiness"] if d else "catalog",
                "credential_kind": d["credential"]["kind"] if d else None,
                "installed": bool(installs.get(mcp_slug)),
            }
        )
    missing = [x["name"] for x in servers if x["readiness"] != "ready"]
    return {
        **{k: v for k, v in spec.items() if k != "mcp"},
        "servers": servers,
        "installable": not missing,
        "missing_transports": missing,
        "ready_to_install": all(x["installed"] for x in servers),
    }
