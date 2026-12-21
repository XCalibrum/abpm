# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog gotowych paczek z publicznego portalu Calibrum (``abpm.portal-catalog/1``).

Pobieranie jest opcjonalne (ustawienie ``packs.online``) i tylko na żądanie: katalog jest buforowany w pliku
``<data_dir>/portal-catalog.json``, błąd portalu nie kasuje ostatniej poprawnej kopii, a podgląd paczki niczego
nie instaluje. Do paczki nie trafiają sekrety (te same kontrole co przy imporcie pakietu MCP).
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app import version as app_version
from app.core import local_dirs
from app.core.errors import DomainError, Issue, ValidationFailed
from app.core.outbound import HttpFactory, OutboundDenied
from modules.mcp_gateway.packages import SECRET_LIKE, _walk_strings

CATALOG_FORMAT = "abpm.portal-catalog/1"
PORTAL_CATALOG_URL = "https://xbpm.pl/marketplace/catalog.json"
TTL_SECONDS = 15 * 60
MAX_ITEMS = 500
KINDS = (
    "package",
    "agent",
    "process",
    "mcp",
    "skill",
    "knowledge",
    "service",
    "page",
    "object",
    "guide",
    "bundle",
)
_VERSION = r"^\d+(\.\d+){0,2}$"  # rejestr zapisuje też „1.0”, normalizujemy do x.y.z
_SINGLE = re.compile(r"^abpm\.([a-z]+)/\d+$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Text(_Strict):
    pl: str = Field(default="", max_length=1000)
    en: str = Field(default="", max_length=1000)


def _triple(value: str | None) -> str | None:
    if value is None:
        return None
    parts = value.split(".")
    return ".".join([*parts, *["0"] * (3 - len(parts))])


class PortalItem(_Strict):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,78}$")
    kind: Literal[
        "package",
        "agent",
        "process",
        "mcp",
        "skill",
        "knowledge",
        "service",
        "page",
        "object",
        "guide",
        "bundle",
    ]
    name: Text
    description: Text = Field(default_factory=Text)
    icon: str | None = Field(default=None, max_length=70000)
    category: str = Field(default="", max_length=60)
    version: str = Field(pattern=_VERSION)
    min_version: str | None = Field(default=None, pattern=_VERSION)
    pack_url: str = Field(max_length=500, pattern=r"^https://")
    featured: bool = False
    order: int = 0
    source: str | None = Field(default=None, max_length=500)
    verified_at: str | None = Field(default=None, max_length=10)

    @field_validator("version", "min_version")
    @classmethod
    def _normalize(cls, value: str | None) -> str | None:
        return _triple(value)


class PortalCatalog(_Strict):
    format: Literal["abpm.portal-catalog/1"]
    generated_at: str | None = None
    items: list[dict[str, Any]] = Field(max_length=MAX_ITEMS)


class PortalError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("mcp.portal", message, status_code=502)


def _path() -> Path:
    base = local_dirs._config.data_dir or Path("./var").resolve()
    return base / "portal-catalog.json"


def parse_catalog(raw: Any) -> list[dict[str, Any]]:
    """Waliduje JSON portalu. Odrzuca nieznane pola, adresy inne niż https i teksty podobne do sekretów."""
    if not isinstance(raw, dict):
        raise ValidationFailed(
            "Katalog portalu ma zły format.", [Issue("mcp.portal", "Zły format.")]
        )
    for text in _walk_strings(raw):
        if SECRET_LIKE.search(text):
            raise ValidationFailed(
                "Katalog portalu zawiera wartość podobną do sekretu.",
                [Issue("mcp.portal_secret", "W katalogu nie ma miejsca na sekrety.")],
            )
    try:
        doc = PortalCatalog.model_validate(raw)
    except ValidationError as exc:
        issues = [
            Issue("mcp.portal", e["msg"], ".".join(str(p) for p in e["loc"]))
            for e in exc.errors()[:10]
        ]
        raise ValidationFailed("Katalog portalu ma błędy.", issues) from exc
    seen: set[str] = set()
    out = []
    for raw_item in doc.items:
        try:
            item = PortalItem.model_validate(raw_item)
        except ValidationError:
            continue  # jedna zła pozycja nie psuje całego katalogu
        if item.slug in seen:
            continue
        seen.add(item.slug)
        out.append(item.model_dump(mode="json"))
    return out


def supported(item: dict[str, Any], current: str | None = None) -> bool:
    """Czy paczka działa z bieżącą wersją XBPM (brak ``min_version`` = tak)."""
    need = item.get("min_version")
    if not need:
        return True
    return app_version.parse(current or app_version.VERSION) >= app_version.parse(need)


def _read_cache() -> dict[str, Any] | None:
    try:
        data: dict[str, Any] = json.loads(_path().read_text(encoding="utf-8"))
        parse_catalog({"format": CATALOG_FORMAT, "items": data["items"]})
        return data
    except (OSError, ValueError, KeyError, DomainError):
        return None


def _write_cache(items: list[dict[str, Any]]) -> dict[str, Any]:
    data = {"fetched_at": time.time(), "items": items}
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return data


async def _download(http: HttpFactory, url: str) -> Any:
    try:
        async with http.client(timeout=20) as client:
            resp = await client.get(url, headers={"Accept": "application/json"})
    except OutboundDenied as exc:
        raise PortalError(f"Adres portalu jest zablokowany: {exc.message}") from exc
    except httpx.HTTPError as exc:
        raise PortalError("Nie udało się połączyć z portalem Calibrum.") from exc
    if resp.status_code != 200:
        raise PortalError(f"Portal odpowiedział błędem {resp.status_code}.")
    try:
        return resp.json()
    except ValueError as exc:
        raise PortalError("Portal zwrócił nieczytelną odpowiedź.") from exc


async def load(
    http: HttpFactory, *, online: bool, refresh: bool = False, url: str = PORTAL_CATALOG_URL
) -> dict[str, Any]:
    """Katalog z bufora albo z portalu. Zwraca ``items`` i stan (``online``, ``fetched_at``, ``error``, ``stale``).

    Bez ``refresh`` internet jest używany tylko wtedy, gdy bufor jest pusty albo starszy niż TTL.
    Błąd portalu zostawia ostatnią poprawną kopię i podaje przyczynę.
    """
    cache = _read_cache()
    fresh = cache is not None and time.time() - cache["fetched_at"] < TTL_SECONDS
    error: str | None = None
    if online and (refresh or not fresh):
        try:
            cache = _write_cache(parse_catalog(await _download(http, url)))
            fresh = True
        except DomainError as exc:
            error = exc.message
    elif not online:
        error = "Pobieranie katalogu z internetu jest wyłączone w Ustawieniach."
    items = cache["items"] if cache else []
    return {
        "items": items,
        "online": online,
        "fetched_at": (
            datetime.fromtimestamp(cache["fetched_at"], UTC).isoformat() if cache else None
        ),
        "error": error,
        "stale": bool(cache) and not fresh,
    }


def view(item: dict[str, Any], lang: str = "pl") -> dict[str, Any]:

    def pick(t: dict[str, str]) -> str:
        return t.get(lang) or t.get("pl") or t.get("en") or ""

    return {
        "slug": item["slug"],
        "kind": item["kind"],
        "name": pick(item["name"]),
        "description": pick(item["description"]),
        "icon": item.get("icon"),
        "category": item["category"],
        "version": item["version"],
        "min_version": item.get("min_version"),
        "featured": item["featured"],
        "supported": supported(item),
        "source": item.get("source"),
        "verified_at": item.get("verified_at"),
    }


def listing(
    state: dict[str, Any],
    *,
    q: str = "",
    kind: str = "",
    letter: str = "",
    lang: str = "pl",
    limit: int = 24,
    offset: int = 0,
) -> dict[str, Any]:
    rows = [view(i, lang) for i in state["items"]]
    needle = q.strip().casefold()
    if needle:
        rows = [r for r in rows if needle in r["name"].casefold()]
    kinds = {k.strip() for k in kind.split(",") if k.strip()}
    if kinds:
        rows = [r for r in rows if r["kind"] in kinds]
    letters: dict[str, int] = {}
    for r in rows:
        key = r["name"][:1].upper() or "#"
        letters[key] = letters.get(key, 0) + 1
    if letter:
        rows = [r for r in rows if r["name"][:1].upper() == letter.upper()]
    order = {i["slug"]: (not i["featured"], i["order"]) for i in state["items"]}
    rows.sort(key=lambda r: (*order[r["slug"]], r["name"].casefold()))
    page = rows[max(0, offset) : max(0, offset) + max(1, min(limit, 100))]
    return {
        "items": page,
        "total": len(rows),
        "letters": dict(sorted(letters.items())),
        **{k: state[k] for k in ("online", "fetched_at", "error", "stale")},
    }


async def fetch_pack(http: HttpFactory, item: dict[str, Any]) -> Any:
    """Pobiera ``pack.json`` paczki. Za starą wersję XBPM zgłasza błąd przed pobraniem."""
    if not supported(item):
        raise PortalError(
            f"Paczka wymaga XBPM w wersji {item['min_version']} lub nowszej.",
        )
    return wrap(await _download(http, item["pack_url"]), item)


def wrap(raw: Any, item: dict[str, Any]) -> Any:
    """Pojedynczy plik ``abpm.<rodzaj>/N`` (np. serwer MCP) to paczka jednego elementu: import ma jedną drogę."""
    match = _SINGLE.match(str(raw.get("format", ""))) if isinstance(raw, dict) else None
    if match is None or match[1] in ("package", "bundle") or match[1] not in KINDS:
        return raw
    name = str(raw.get("name") or raw.get("title") or item["name"]["pl"]).strip()
    return {
        "format": "abpm.package/1",
        "name": item["name"]["pl"],
        "description": item["description"]["pl"],
        "min_version": raw.get("min_version") or item.get("min_version") or "",
        "items": [{"kind": match[1], "name": name, "file": raw}],
    }
