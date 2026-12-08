# SPDX-License-Identifier: LicenseRef-ABPM
"""Konektor Confluence przez REST: Cloud (``/wiki/api/v2``) i Data Center (``/rest/api``).

Pozycja listy to link do strony, opcjonalnie „z podstronami”. Strony z ograniczeniami odczytu (własnymi albo
odziedziczonymi) są pomijane, chyba że źródło ma ``include_restricted``. Ograniczenia sprawdzamy przy każdym
przeglądzie, bo ich zmiana nie podnosi wersji strony.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any
from urllib.parse import parse_qs, quote, unquote, unquote_plus, urlsplit

from modules.sources.connectors import (
    BROWSE_LIMIT,
    DocRef,
    Document,
    Env,
    Node,
    Nodes,
    Source,
    SourceError,
    get,
)
from modules.sources.markdown import html_to_markdown

#: alias, bo w klasie metoda ``list`` przesłania wbudowany typ
Labels = list[str]
MAX_PAGES = 1000
BATCH = 50
_PAGE_PATH = re.compile(r"/spaces/[^/]+/(?:pages|blog)/(?:edit-v2/)?(?:\d{4}/\d{2}/\d{2}/)?(\d+)")
_DISPLAY = re.compile(r"/display/([^/]+)/([^/?#]+)")
_TINY = re.compile(r"/x/([A-Za-z0-9_\-+/]+)")


def flavor_of(source: Source) -> str:
    configured = source.config.get("flavor")
    if configured:
        return str(configured)
    host = urlsplit(source.value).hostname or ""
    return "cloud" if host.endswith(".atlassian.net") else "datacenter"


def base_of(source: Source) -> str:
    """Adres, od którego liczone są ścieżki API (Cloud: z ``/wiki``)."""
    parts = urlsplit(source.value.strip())
    origin = f"{parts.scheme}://{parts.netloc}"
    if flavor_of(source) == "cloud":
        return origin + "/wiki"
    return origin + parts.path.rstrip("/")


def decode_tiny(code: str) -> str | None:
    """Skrócony link ``/x/KOD`` to numer strony zapisany w base64 (młodsze bajty najpierw)."""
    text = code.strip("/").replace("-", "/").replace("_", "+")
    if not 1 <= len(text) <= 11:
        return None
    try:
        raw = base64.b64decode(text.ljust(11, "A") + "=", validate=True)
    except (binascii.Error, ValueError):
        return None
    number = int.from_bytes(raw, "little")
    return str(number) if number else None


def parse_link(link: str) -> tuple[str | None, tuple[str, str] | None]:
    """``(id strony, None)`` albo ``(None, (przestrzeń, tytuł))``; oba puste = to nie jest link do strony."""
    parts = urlsplit(link)
    page = parse_qs(parts.query).get("pageId")
    if page and page[0].isdigit():
        return page[0], None
    if match := _PAGE_PATH.search(parts.path):
        return match.group(1), None
    if match := _TINY.search(parts.path):
        return decode_tiny(match.group(1)), None
    if match := _DISPLAY.search(parts.path):
        return None, (unquote(match.group(1)), unquote_plus(match.group(2)))
    return None, None


class ConfluenceConnector:
    def __init__(self, source: Source, env: Env) -> None:
        self.source = source
        self.env = env
        self.flavor = flavor_of(source)
        self.base = base_of(source)
        self.include_restricted = bool(source.config.get("include_restricted"))
        self._headers: dict[str, str] | None = None
        self._restricted: set[str] = set()
        self._spaces: dict[str, str] = {}
        self.notice = ""

    def check_ref(self, link: str) -> str | None:
        """Powód odrzucenia linku albo ``None``."""
        if urlsplit(link).netloc.lower() != urlsplit(self.base).netloc.lower():
            return f"Link spoza adresu źródła ({urlsplit(self.base).netloc})."
        page_id, titled = parse_link(link)
        if page_id is None and (titled is None or self.flavor == "cloud"):
            return "To nie jest link do strony Confluence."
        return None

    async def _json(self, path: str) -> dict[str, Any]:
        if self._headers is None:
            credential = self.source.credential_id
            headers = await self.env.credential_headers(credential) if credential else {}
            self._headers = {**headers, "Accept": "application/json"}
        response = await get(self.env, self.base + path, self._headers)
        try:
            data = response.json()
        except ValueError as exc:
            raise SourceError(
                "Confluence zwrócił odpowiedź, która nie jest JSON. Sprawdź adres i poświadczenie."
            ) from exc
        if not isinstance(data, dict):
            raise SourceError("Confluence zwrócił nieoczekiwaną odpowiedź.")
        return data

    def key_of(self, ref: str) -> str:
        """Ta sama strona pod różnymi postaciami linku ma ten sam klucz."""
        return parse_link(ref)[0] or ref

    async def _listing(self, path: str) -> list[dict[str, Any]]:
        """Wszystkie wyniki listy (kolejne strony odpowiedzi), najwyżej ``BROWSE_LIMIT``."""
        found: list[dict[str, Any]] = []
        glue = "&" if "?" in path else "?"
        current = f"{path}{glue}limit=100"
        while current and len(found) < BROWSE_LIMIT:
            data = await self._json(current)
            results = data.get("results") or []
            found += results
            if self.flavor == "cloud":
                nxt = str((data.get("_links") or {}).get("next") or "")
                current = nxt[len("/wiki") :] if nxt.startswith("/wiki/") else ""
            else:
                current = f"{path}{glue}limit=100&start={len(found)}" if len(results) == 100 else ""
        return found[:BROWSE_LIMIT]

    async def browse(self, ref: str) -> Nodes:
        """Bez ``ref`` przestrzenie, ``space:…`` strony najwyższego poziomu, link strony jej podstrony."""
        cloud = self.flavor == "cloud"
        if not ref:
            rows = await self._listing("/api/v2/spaces" if cloud else "/rest/api/space")
            return [
                Node(
                    f"space:{r['id'] if cloud else quote(str(r['key']), safe='~')}",
                    f"{r.get('name') or r.get('key')} ({r.get('key')})",
                    "space",
                    selectable=False,
                    expandable=True,
                )
                for r in rows
            ]
        if ref.startswith("space:"):
            space = ref.removeprefix("space:")
            if not re.fullmatch(r"[A-Za-z0-9_~%.\-]+", space) or ".." in space:
                raise SourceError("Nieznana przestrzeń.")
            rows = await self._listing(
                f"/api/v2/spaces/{space}/pages?depth=root"
                if cloud
                else f"/rest/api/space/{space}/content/page?depth=root"
            )
        else:
            page_id = await self._page_id(ref)
            rows = await self._listing(
                f"/api/v2/pages/{page_id}/children"
                if cloud
                else f"/rest/api/content/{page_id}/child/page"
            )
        return [
            Node(
                f"{self.base}/pages/viewpage.action?pageId={r['id']}",
                str(r.get("title") or r["id"]),
                "page",
                expandable=True,
            )
            for r in rows
        ]

    async def _page_id(self, link: str) -> str:
        if problem := self.check_ref(link):
            raise SourceError(problem)
        page_id, titled = parse_link(link)
        if page_id:
            return page_id
        assert titled is not None
        space, title = titled
        data = await self._json(
            f"/rest/api/content?spaceKey={quote(space)}&title={quote(title)}&limit=1"
        )
        results = data.get("results") or []
        if not results:
            raise SourceError("Strona nie istnieje albo konto jej nie widzi.", "gone")
        return str(results[0]["id"])

    async def _has_restriction(self, page_id: str) -> bool:
        data = await self._json(f"/rest/api/content/{page_id}/restriction/byOperation/read")
        restrictions = data.get("restrictions") or {}
        return any(
            (restrictions.get(kind) or {}).get("results")
            or (restrictions.get(kind) or {}).get("size")
            for kind in ("user", "group")
        )

    async def _ancestors(self, page_id: str) -> list[str]:
        if self.flavor == "cloud":
            data = await self._json(f"/api/v2/pages/{page_id}/ancestors?limit=100")
            return [str(a["id"]) for a in data.get("results") or []]
        data = await self._json(f"/rest/api/content/{page_id}?expand=ancestors")
        return [str(a["id"]) for a in data.get("ancestors") or []]

    async def _children(self, page_id: str) -> list[str]:
        found: list[str] = []
        if self.flavor == "cloud":
            path = f"/api/v2/pages/{page_id}/children?limit=100"
            while path and len(found) < MAX_PAGES:
                data = await self._json(path)
                found += [str(r["id"]) for r in data.get("results") or []]
                nxt = str((data.get("_links") or {}).get("next") or "")
                # odnośnik jest względny wobec serwera i zaczyna się od /wiki
                path = nxt[len("/wiki") :] if nxt.startswith("/wiki/") else ""
            return found
        start = 0
        while len(found) < MAX_PAGES:
            data = await self._json(
                f"/rest/api/content/{page_id}/child/page?limit=100&start={start}"
            )
            results = data.get("results") or []
            found += [str(r["id"]) for r in results]
            if len(results) < 100:
                break
            start += len(results)
        return found

    async def _versions(self, ids: list[str]) -> dict[str, str]:
        versions: dict[str, str] = {}
        if self.flavor == "cloud":
            for start in range(0, len(ids), BATCH):
                query = "&".join(f"id={i}" for i in ids[start : start + BATCH])
                data = await self._json(f"/api/v2/pages?{query}&limit={BATCH}")
                for page in data.get("results") or []:
                    number = (page.get("version") or {}).get("number")
                    if number is not None:
                        versions[str(page["id"])] = str(number)
            return versions
        for page_id in ids:
            data = await self._json(f"/rest/api/content/{page_id}?expand=version")
            number = (data.get("version") or {}).get("number")
            if number is not None:
                versions[page_id] = str(number)
        return versions

    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        root = await self._page_id(ref)
        ids = [root]
        self._restricted = set()
        self.notice = ""
        if not self.include_restricted:
            for page_id in [root, *await self._ancestors(root)]:
                if await self._has_restriction(page_id):
                    self._restricted.add(root)
                    break
        queue = [root]
        while include_children and queue and not self.notice:
            parent = queue.pop(0)
            for child in await self._children(parent):
                if child in ids:
                    continue
                if len(ids) >= MAX_PAGES:
                    self.notice = (
                        f"Wzięto pierwsze {MAX_PAGES} stron, reszta jest pominięta. "
                        "Wybierz mniejsze gałęzie."
                    )
                    continue
                ids.append(child)
                queue.append(child)
                if not self.include_restricted and (
                    parent in self._restricted or await self._has_restriction(child)
                ):
                    self._restricted.add(child)
        versions = await self._versions([i for i in ids if i not in self._restricted])
        # strona ograniczona dostaje brak wersji, więc trafia do ``fetch``, które ją odrzuca
        return [DocRef(i, versions.get(i)) for i in ids]

    async def fetch(self, ref: DocRef) -> Document:
        page_id = ref.external_id
        if page_id in self._restricted:
            raise SourceError(
                "Strona ma ograniczenia odczytu w Confluence i nie jest indeksowana.", "restricted"
            )
        return await (self._cloud(page_id) if self.flavor == "cloud" else self._datacenter(page_id))

    async def _cloud(self, page_id: str) -> Document:
        page = await self._json(f"/api/v2/pages/{page_id}?body-format=storage")
        labels = await self._json(f"/api/v2/pages/{page_id}/labels?limit=100")
        space_id = str(page.get("spaceId") or "")
        if space_id and space_id not in self._spaces:
            space = await self._json(f"/api/v2/spaces/{space_id}")
            self._spaces[space_id] = str(space.get("key") or space_id)
        version = page.get("version") or {}
        webui = str(
            (page.get("_links") or {}).get("webui") or f"/pages/viewpage.action?pageId={page_id}"
        )
        return self._document(
            page_id,
            page,
            version=version.get("number"),
            updated=version.get("createdAt"),
            author=None,
            url=self.base + webui,
            space=self._spaces.get(space_id, ""),
            labels=[str(x.get("name")) for x in labels.get("results") or []],
        )

    async def _datacenter(self, page_id: str) -> Document:
        page = await self._json(
            f"/rest/api/content/{page_id}?expand=body.storage,version,space,metadata.labels"
        )
        version = page.get("version") or {}
        webui = str(
            (page.get("_links") or {}).get("webui") or f"/pages/viewpage.action?pageId={page_id}"
        )
        labels = ((page.get("metadata") or {}).get("labels") or {}).get("results") or []
        return self._document(
            page_id,
            page,
            version=version.get("number"),
            updated=version.get("when"),
            author=(version.get("by") or {}).get("displayName"),
            url=self.base + webui,
            space=str((page.get("space") or {}).get("key") or ""),
            labels=[str(x.get("name")) for x in labels],
        )

    def _document(
        self,
        page_id: str,
        page: dict[str, Any],
        *,
        version: Any,
        updated: Any,
        author: Any,
        url: str,
        space: str,
        labels: Labels,
    ) -> Document:
        html = str(((page.get("body") or {}).get("storage") or {}).get("value") or "")
        return Document(
            external_id=page_id,
            title=str(page.get("title") or page_id),
            text=html_to_markdown(html).replace("\x00", ""),
            url=url,
            version=None if version is None else str(version),
            updated_at=None if updated is None else str(updated),
            author=None if author is None else str(author),
            attributes={"space": space, "labels": labels, "anchor_style": self.flavor},
        )
