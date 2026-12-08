# SPDX-License-Identifier: LicenseRef-ABPM
"""Treść dokumentu: HTML na Markdown, podział na sekcje wg nagłówków i na fragmenty."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from html.parser import HTMLParser

#: docelowa długość fragmentu w znakach (ok. 400 do 600 tokenów)
CHUNK_CHARS = 1800
CHUNK_OVERLAP = 200

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_SKIP = {
    "script",
    "style",
    "noscript",
    "nav",
    "header",
    "footer",
    "svg",
    "form",
    "button",
    "ac:parameter",
}
_BLOCK = {"p", "div", "section", "article", "main", "table", "ul", "ol", "blockquote", "br", "hr"}


class _Markdown(HTMLParser):
    """Mały, odporny konwerter: nagłówki, akapity, listy, tabele, kod i linki. Reszta jako tekst."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.pre = 0
        self.cell: list[str] | None = None
        self.row: list[str] = []
        self.rows = 0
        self.href: list[str | None] = []

    def _emit(self, text: str) -> None:
        (self.cell if self.cell is not None else self.out).append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if len(tag) == 2 and tag[0] == "h" and tag[1] in "123456":
            self._emit("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("pre", "ac:plain-text-body"):
            self.pre += 1
            self._emit("\n\n```\n")
        elif tag == "li":
            self._emit("\n- ")
        elif tag == "table":
            self.rows = 0
            self._emit("\n\n")
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "a":
            href = dict(attrs).get("href")
            self.href.append(href if href and href.startswith(("http://", "https://")) else None)
            if self.href[-1]:
                self._emit("[")
        elif tag in _BLOCK:
            self._emit("\n\n" if tag != "br" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in ("pre", "ac:plain-text-body") and self.pre:
            self.pre -= 1
            self._emit("\n```\n\n")
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()).replace("|", "\\|"))
            self.cell = None
        elif tag == "tr" and self.row:
            self.out.append("\n| " + " | ".join(self.row) + " |")
            self.rows += 1
            if self.rows == 1:
                self.out.append("\n|" + " --- |" * len(self.row))
            self.row = []
        elif tag == "a" and self.href:
            href = self.href.pop()
            if href:
                self._emit(f"]({href})")
        elif tag in _BLOCK or (len(tag) == 2 and tag[0] == "h"):
            self._emit("\n\n")

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        self._emit(data if self.pre else re.sub(r"\s+", " ", data))

    def unknown_decl(self, data: str) -> None:
        # Confluence: treść bloków kodu leży w <![CDATA[...]]>
        if data.startswith("CDATA[") and not self.skip:
            self._emit(data[6:])


def html_to_markdown(html: str) -> str:
    parser = _Markdown()
    parser.feed(html)
    parser.close()
    text = "".join(parser.out)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+(?=[#|\-\[])", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def anchor_of(title: str) -> str:
    slug = re.sub(r"[^\w\- ]", "", title.strip().lower())
    return re.sub(r"\s+", "-", slug)[:300]


@dataclass(frozen=True)
class Section:
    heading_path: list[str]
    anchor: str
    text: str


def split_sections(markdown: str) -> list[Section]:
    """Sekcja = nagłówek i treść do następnego nagłówka. Bez nagłówków: jedna sekcja."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    fenced = False

    def flush() -> None:
        text = "\n".join(body).strip()
        if text:
            titles = [t for _, t in path]
            sections.append(Section(titles, anchor_of(titles[-1]) if titles else "", text))
        body.clear()

    for line in markdown.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        match = None if fenced else _HEADING.match(line)
        if match is None:
            body.append(line)
            continue
        flush()
        level = len(match.group(1))
        while path and path[-1][0] >= level:
            path.pop()
        path.append((level, match.group(2)[:300]))
    flush()
    return sections


def split_chunks(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Tnie długą sekcję po liniach (wiersz tabeli zostaje cały), z małą zakładką."""
    if len(text) <= size:
        return [text]
    lines: list[str] = []
    for line in text.splitlines():
        while len(line) > size:
            cut = line.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            lines.append(line[:cut])
            line = line[cut:].lstrip()
        lines.append(line)
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for line in lines:
        if current and length + len(line) + 1 > size:
            chunks.append("\n".join(current).strip())
            tail: list[str] = []
            kept = 0
            for prev in reversed(current):
                if kept + len(prev) > overlap:
                    break
                tail.insert(0, prev)
                kept += len(prev) + 1
            current, length = tail, kept
        current.append(line)
        length += len(line) + 1
    if current:
        chunks.append("\n".join(current).strip())
    return [c for c in chunks if c]
