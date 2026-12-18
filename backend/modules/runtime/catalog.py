# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog modeli wykonawców: Claude CLI (aliasy), Copilot CLI (z ``copilot help config``), Cursor CLI (``--list-models``), API OpenAI (``GET /models``).

Listy z sieci/CLI są krótko pamiętane w pamięci procesu (``TTL``); błąd pobrania nie przerywa pracy —
zwracamy pustą listę z opisem problemu, a UI pozwala wpisać nazwę modelu ręcznie.
"""

from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from modules import settings
from modules.services import ServiceGateway

TTL = 300.0
NO_TOOLS = "bez obsługi narzędzi"
NO_CHAT = "nie jest modelem czatu"
CLAUDE_DETAIL = {
    "sonnet": "szybki, uniwersalny",
    "opus": "najmocniejszy",
    "haiku": "najtańszy i najszybszy",
}


def _is_local(url: str) -> bool:
    """Serwer we własnej sieci (Ollama). Chmurowych dostawców nie pytamy o ścieżki, których nie znają."""
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost" or host.endswith(".local") or "." not in host:
        return bool(host)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


@dataclass
class Catalog:
    items: list[dict[str, str]] = field(default_factory=list)
    #: powód, dla którego lista jest pusta albo niepełna (po ludzku)
    problem: str | None = None


class ModelCatalog:
    def __init__(
        self, services: ServiceGateway, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.services = services
        self.transport = transport
        self._cache: dict[tuple[str, ...], tuple[float, Catalog]] = {}

    def forget(self) -> None:
        self._cache.clear()

    async def models(self, s: AsyncSession, runtime: str, *, refresh: bool = False) -> Catalog:
        if runtime == "claude-cli":
            return Catalog(
                [
                    {"id": m, "label": m.capitalize(), "detail": CLAUDE_DETAIL[m]}
                    for m in settings.MODELS
                ]
            )
        if runtime == "copilot-cli":
            configured = str(await settings.get_value(s, settings.COPILOT_CLI_PATH))
            return await self._cached(
                ("copilot", configured), refresh, lambda: self._copilot(configured)
            )
        if runtime == "cursor-cli":
            configured = str(await settings.get_value(s, settings.CURSOR_CLI_PATH))
            return await self._cached(
                ("cursor", configured), refresh, lambda: self._cursor(configured)
            )
        if runtime == "openai-compatible":
            base = str(await settings.get_value(s, settings.OPENAI_BASE_URL)).strip().rstrip("/")
            cred = str(await settings.get_value(s, settings.OPENAI_CREDENTIAL)).strip()
            if not base:
                return Catalog(problem="Podaj adres API w Ustawieniach, żeby pobrać listę modeli.")
            return await self._cached(
                ("openai", base, cred), refresh, lambda: self._openai(base, cred)
            )
        return Catalog(problem="Nieznany wykonawca.")

    async def _cached(self, key: tuple[str, ...], refresh: bool, load: Any) -> Catalog:
        hit = self._cache.get(key)
        if hit and not refresh and time.monotonic() - hit[0] < TTL:
            return hit[1]
        result: Catalog = await load()
        if not result.problem:  # błędów nie pamiętamy — po naprawie lista ma się pojawić od razu
            self._cache[key] = (time.monotonic(), result)
        return result

    async def _copilot(self, configured: str) -> Catalog:
        names = await settings.list_copilot_models(configured)
        if not names:
            return Catalog(
                problem="Nie udało się odczytać listy modeli z Copilot CLI. Sprawdź instalację w Ustawieniach."
            )
        return Catalog([{"id": n, "label": n, "detail": ""} for n in names])

    async def _cursor(self, configured: str) -> Catalog:
        names = await settings.list_cursor_models(configured)
        if not names:
            return Catalog(
                problem="Nie udało się odczytać listy modeli z Cursor CLI. Sprawdź instalację w Ustawieniach."
            )
        return Catalog([{"id": n, "label": n, "detail": ""} for n in names])

    async def _openai(self, base: str, credential_id: str) -> Catalog:
        try:
            headers = await self.services.credential_headers(credential_id) if credential_id else {}
            async with httpx.AsyncClient(
                transport=self.transport or self.services.http.transport(allow_local=True),
                timeout=httpx.Timeout(20, connect=10),
            ) as client:
                resp = await client.get(f"{base}/models", headers=headers)
            if resp.status_code in (401, 403):
                return Catalog(
                    problem="Dostawca odrzucił klucz API. Sprawdź poświadczenie w Ustawieniach."
                )
            if resp.status_code >= 400:
                return Catalog(
                    problem=f"Dostawca nie udostępnia listy modeli (błąd {resp.status_code}). Wpisz nazwę modelu ręcznie."
                )
            rows = resp.json().get("data") or []
        except (httpx.HTTPError, ValueError, AttributeError):
            return Catalog(
                problem="Nie udało się pobrać listy modeli. Sprawdź adres API i klucz w Ustawieniach."
            )
        except (
            Exception
        ) as exc:  # poświadczenie nieznane/uszkodzone — komunikat domeny, bez sekretów
            return Catalog(
                problem=str(getattr(exc, "message", "Nie udało się użyć poświadczenia."))
            )
        ids = sorted({str(r.get("id")) for r in rows if isinstance(r, dict) and r.get("id")})
        caps = await self._ollama_capabilities(base, credential_id)
        items = []
        for i in ids:
            item = {"id": i, "label": i, "detail": ""}
            known = caps.get(i)
            if known is not None and "tools" not in known:
                item["detail"] = NO_TOOLS
                item["blocked"] = NO_TOOLS
            elif known is not None and "completion" not in known:
                item["detail"] = NO_CHAT
                item["blocked"] = NO_CHAT
            items.append(item)
        return Catalog(items)

    async def _ollama_capabilities(self, base: str, credential_id: str) -> dict[str, set[str]]:
        """Możliwości modeli z natywnego API Ollamy (``/api/tags``), puste dla innych dostawców.

        Serwery bez tego endpointu (OpenAI, LM Studio) dają pustą mapę: wtedy niczego nie blokujemy.
        """
        root = base.removesuffix("/v1")
        if root == base or not _is_local(root):
            return {}
        try:
            headers = await self.services.credential_headers(credential_id) if credential_id else {}
            async with httpx.AsyncClient(
                transport=self.transport or self.services.http.transport(allow_local=True),
                timeout=httpx.Timeout(20, connect=10),
            ) as client:
                resp = await client.get(f"{root}/api/tags", headers=headers)
            rows = resp.json().get("models") or [] if resp.status_code < 400 else []
        except Exception:  # to tylko ulepszenie listy, jej brak nie może jej psuć
            return {}
        out: dict[str, set[str]] = {}
        for r in rows:
            if isinstance(r, dict) and isinstance(r.get("capabilities"), list):
                out[str(r.get("name") or r.get("model"))] = {str(c) for c in r["capabilities"]}
        return out


def page(items: list[dict[str, str]], q: str, limit: int, offset: int) -> dict[str, Any]:
    needle = q.strip().lower()
    rows = (
        [i for i in items if needle in i["id"].lower() or needle in i["detail"].lower()]
        if needle
        else items
    )
    return {"items": rows[offset : offset + limit], "total": len(rows)}
