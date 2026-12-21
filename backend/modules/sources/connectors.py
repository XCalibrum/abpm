# SPDX-License-Identifier: LicenseRef-ABPM
"""Konektory: jak z pozycji listy zrobić dokumenty. Rdzeń indeksu nie zna systemów źródłowych."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx

from app.core import local_dirs
from app.core.errors import DomainError
from app.core.outbound import HttpFactory, OutboundDenied
from modules.sources import extract
from modules.sources.markdown import html_to_markdown

MAX_DOCUMENTS = 500
MAX_BYTES = 1_000_000
#: pozycji jednego poziomu przy przeglądaniu źródła
BROWSE_LIMIT = 500
TEXT_SUFFIXES = {
    ".md",
    ".markdown",
    ".txt",
    ".rst",
    ".adoc",
    ".html",
    ".htm",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
}
#: dokumenty biurowe w katalogu: tekst wyciąga ``extract``
DOCUMENT_SUFFIXES = {".pdf", ".docx", ".doc"}
MAX_DOCUMENT_BYTES = 30_000_000
SKIP_DIRS = {"node_modules", "__pycache__", "dist", "build", "target", "venv"}


class SourceError(DomainError):
    """Błąd pobierania z czytelną przyczyną; ``status`` trafia na pozycję listy."""

    status_code = 502

    def __init__(self, message: str, status: str = "error", code: str = "sources.fetch") -> None:
        super().__init__(code, message)
        self.status = status


@dataclass(frozen=True)
class DocRef:
    external_id: str
    #: wersja u źródła; ``None`` = zmianę wykrywa dopiero hash treści
    version: str | None = None


@dataclass
class Document:
    external_id: str
    title: str
    text: str
    url: str = ""
    version: str | None = None
    updated_at: str | None = None
    author: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Node:
    """Element do wyboru przy przeglądaniu źródła."""

    ref: str
    title: str
    kind: str  # space | folder | page | file
    #: można dodać do listy
    selectable: bool = True
    #: ma sens rozwinąć niżej
    expandable: bool = False


#: alias, bo w klasach metoda ``list`` przesłania wbudowany typ
Nodes = list[Node]


@dataclass(frozen=True)
class Source:
    """Konfiguracja źródła potrzebna konektorom (bez sekretów)."""

    id: str
    kind: str
    title: str
    value: str
    credential_id: str | None
    config: dict[str, Any]


#: id serwera MCP → jego narzędzia (nazwa, opis, schemat, tylko do odczytu)
McpTools = Callable[[str], Awaitable[list[dict[str, Any]]]]
#: id serwera, narzędzie, argumenty → tekst wyniku
McpCall = Callable[[str, str, dict[str, Any]], Awaitable[str]]


@dataclass(frozen=True)
class Env:
    http: HttpFactory
    credential_headers: Callable[[str], Awaitable[dict[str, str]]]
    mcp_tools: McpTools | None = None
    mcp_call: McpCall | None = None


class Connector(Protocol):
    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        """Dokumenty pozycji. Czego tu nie ma, znika z indeksu."""
        ...

    async def fetch(self, ref: DocRef) -> Document: ...


async def get(env: Env, url: str, headers: dict[str, str]) -> httpx.Response:
    """GET z polityką SSRF i czytelnym błędem. Bez przekierowań."""
    try:
        async with env.http.client(timeout=30) as client:
            response = await client.get(url, headers=headers)
    except OutboundDenied as exc:
        raise SourceError(f"Połączenie jest zablokowane: {exc.message}") from exc
    except httpx.HTTPError as exc:
        raise SourceError(
            f"Nie udało się połączyć z {urlsplit(url).hostname} ({type(exc).__name__})."
        ) from exc
    if response.status_code in (401, 403):
        raise SourceError("Brak dostępu. Sprawdź poświadczenie i uprawnienia konta.", "gone")
    if response.status_code in (404, 410):
        raise SourceError("Strona nie istnieje albo konto jej nie widzi.", "gone")
    if response.status_code == 429:
        raise SourceError("System źródłowy ogranicza liczbę zapytań. Spróbujemy później.")
    if response.status_code >= 300:
        raise SourceError(f"System źródłowy odpowiedział kodem {response.status_code}.")
    return response


class TextConnector:
    def __init__(self, source: Source) -> None:
        self.source = source

    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        return [DocRef("text")]

    async def fetch(self, ref: DocRef) -> Document:
        return Document("text", self.source.title, self.source.value)


class DirConnector:
    """Pliki tekstowe z katalogu na serwerze. Dowiązania poza katalog są pomijane."""

    def __init__(self, source: Source) -> None:
        self.root = Path(source.value)
        #: ref pozycji obejmującej cały katalog
        self.whole = source.value.strip()[:2000]
        self.notice = ""

    def _allowed(self) -> None:
        if local_dirs.touches_data_dir(str(self.root)):
            raise SourceError("Tego katalogu nie można udostępnić, bo zawiera dane XBPM.", "error")

    def _inside(self, ref: str) -> Path:
        """Ścieżka względna pozycji. Nic poza katalogiem źródła."""
        if not self.root.is_dir():
            raise SourceError("Katalog nie istnieje na serwerze.", "gone")
        self._allowed()
        root = self.root.resolve()
        path = (root / ref).resolve()
        if not path.is_relative_to(root):
            raise SourceError("Ścieżka wychodzi poza katalog źródła.")
        return path

    def check_ref(self, ref: str) -> str | None:
        try:
            path = self._inside(ref)
        except SourceError as exc:
            return exc.message
        return None if path.exists() else "Nie ma takiego pliku ani katalogu."

    def _children(self, ref: str) -> Nodes:
        root = self.root.resolve()
        start = self._inside(ref)
        if not start.is_dir():
            return []
        folders: Nodes = []
        files: Nodes = []
        for path in sorted(start.iterdir(), key=lambda p: p.name.lower()):
            name = path.name
            if name.startswith(".") or not path.resolve().is_relative_to(root):
                continue
            relative = path.relative_to(root).as_posix()
            if path.is_dir():
                if name not in SKIP_DIRS:
                    folders.append(Node(relative, name, "folder", expandable=True))
            elif path.suffix.lower() in TEXT_SUFFIXES | DOCUMENT_SUFFIXES:
                files.append(Node(relative, name, "file"))
        return folders + files

    async def browse(self, ref: str) -> Nodes:
        return await asyncio.to_thread(self._children, ref)

    def _files(self, ref: str) -> list[DocRef]:
        if not self.root.is_dir():
            raise SourceError("Katalog nie istnieje na serwerze.", "gone")
        self._allowed()
        root = self.root.resolve()
        start = root if ref == self.whole else self._inside(ref)
        if not start.exists():
            raise SourceError("Nie ma takiego pliku ani katalogu.", "gone")
        walk = os.walk(start) if start.is_dir() else [(str(start.parent), [], [start.name])]
        found: list[DocRef] = []
        for current, dirs, files in walk:
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
            for name in sorted(files):
                path = Path(current) / name
                suffix = path.suffix.lower()
                if name.startswith(".") or suffix not in TEXT_SUFFIXES | DOCUMENT_SUFFIXES:
                    continue
                real = path.resolve()
                if not real.is_relative_to(root):
                    continue
                stat = real.stat()
                if stat.st_size > (
                    MAX_DOCUMENT_BYTES if suffix in DOCUMENT_SUFFIXES else MAX_BYTES
                ):
                    continue
                if len(found) >= MAX_DOCUMENTS:
                    self.notice = f"Wzięto pierwsze {MAX_DOCUMENTS} plików, reszta jest pominięta."
                    return found
                found.append(
                    DocRef(path.relative_to(root).as_posix(), f"{stat.st_mtime_ns}-{stat.st_size}")
                )
        return found

    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        return await asyncio.to_thread(self._files, ref)

    async def fetch(self, ref: DocRef) -> Document:
        self._allowed()
        root = self.root.resolve()
        path = (root / ref.external_id).resolve()
        if not path.is_relative_to(root):
            raise SourceError("Ścieżka wychodzi poza katalog źródła.")
        if path.suffix.lower() in DOCUMENT_SUFFIXES:
            text = await asyncio.to_thread(_document_text, path, ref.external_id)
        else:
            try:
                raw = await asyncio.to_thread(path.read_text, "utf-8", "replace")
            except OSError as exc:
                raise SourceError(f"Nie udało się odczytać pliku {ref.external_id}.") from exc
            text = html_to_markdown(raw) if path.suffix.lower() in (".html", ".htm") else raw
        return Document(
            ref.external_id,
            path.name,
            text.replace("\x00", ""),
            url=path.as_uri(),
            version=ref.version,
            attributes={"path": ref.external_id},
        )


def _document_text(path: Path, name: str) -> str:
    """Tekst PDF, DOCX albo DOC z katalogu. Rodzaj sprawdzany po zawartości, nie po rozszerzeniu."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise SourceError(f"Nie udało się odczytać pliku {name}.") from exc
    kind = extract.sniff(data, name)
    if kind not in ("pdf", "docx", "doc"):
        raise SourceError(f"{name}: zawartość nie pasuje do rozszerzenia pliku.")
    try:
        result = extract.extract(kind, data)
    except extract.ExtractError as exc:
        raise SourceError(f"{name}: {exc.message}") from exc
    return result.text or result.warning


class UrlConnector:
    """Zwykła strona WWW (jeden adres = jeden dokument)."""

    def __init__(self, source: Source, env: Env) -> None:
        self.source = source
        self.env = env

    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        return [DocRef(ref)]

    def _same_server(self, url: str) -> bool:
        base = urlsplit(self.source.value)
        target = urlsplit(url)
        return (target.scheme, target.netloc.lower()) == (base.scheme, base.netloc.lower())

    async def _get(self, url: str) -> httpx.Response:
        headers: dict[str, str] = {}
        # poświadczenie źródła tylko na jego własny serwer
        if self.source.credential_id and self._same_server(url):
            headers = await self.env.credential_headers(self.source.credential_id)
        return await get(self.env, url, headers)

    async def browse(self, ref: str) -> Nodes:
        """Odnośniki ze strony prowadzące na ten sam serwer."""
        url = ref or self.source.value.strip()
        if not self._same_server(url):
            raise SourceError("Przeglądać można tylko adresy z serwera źródła.")
        response = await self._get(url)
        if "html" not in response.headers.get("content-type", "").lower():
            return []
        parser = _Links()
        parser.feed(response.text[:MAX_BYTES])
        found: dict[str, str] = {}
        for href, label in parser.links:
            target = urldefrag(urljoin(url, href.strip()))[0]
            if target != url and len(target) <= 2000 and self._same_server(target):
                found[target] = found.get(target) or " ".join(label.split())[:200]
        return [
            Node(target, label or urlsplit(target).path or target, "page", expandable=True)
            for target, label in found.items()
        ]

    async def fetch(self, ref: DocRef) -> Document:
        url = ref.external_id
        response = await self._get(url)
        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type and not (
            content_type.startswith("text/") or content_type.endswith(("json", "xml", "yaml"))
        ):
            raise SourceError(f"Ten rodzaj treści nie jest obsługiwany ({content_type}).")
        raw = response.text.replace("\x00", "")[:MAX_BYTES]
        title = url
        if "html" in content_type:
            start = raw.lower().find("<title>")
            end = raw.lower().find("</title>")
            if 0 <= start < end:
                title = " ".join(html_to_markdown(raw[start + 7 : end]).split()) or url
                raw = raw[:start] + raw[end + 8 :]
            raw = html_to_markdown(raw)
        return Document(
            url,
            title[:500],
            raw,
            url=url,
            updated_at=response.headers.get("last-modified"),
        )


class _Links(HTMLParser):
    """Pary (href, tekst odnośnika) w kolejności ze strony."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._label: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._label = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._label.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._label)))
            self._href = None


Factory = Callable[[Source, Env], Connector]

FACTORIES: dict[str, Factory] = {
    "text": lambda source, env: TextConnector(source),
    "dir": lambda source, env: DirConnector(source),
    "url": UrlConnector,
}
