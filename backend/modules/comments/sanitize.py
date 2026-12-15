# SPDX-License-Identifier: LicenseRef-ABPM
"""Oczyszczanie treści komentarza z edytora WYSIWYG: tylko podstawowe znaczniki, bez atrybutów (poza ``href``)."""

from __future__ import annotations

from html import escape
from html.parser import HTMLParser

ALLOWED = {
    "p", "br", "b", "strong", "i", "em", "u", "s", "ul", "ol", "li", "blockquote", "code", "pre", "a",
}  # fmt: skip
ALIASES = {"div": "p", "h1": "p", "h2": "p", "h3": "p"}
VOID = {"br"}
SKIP_CONTENT = {"script", "style", "iframe", "object", "embed", "template"}
SAFE_SCHEMES = ("http://", "https://", "mailto:")


class _Clean(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_CONTENT:
            self.skip += 1
            return
        tag = ALIASES.get(tag, tag)
        if self.skip or tag not in ALLOWED:
            return
        if tag in VOID:
            self.out.append(f"<{tag}>")
            return
        extra = ""
        if tag == "a":
            href = next((v or "" for k, v in attrs if k == "href"), "").strip()
            if not href.lower().startswith(SAFE_SCHEMES):
                return
            extra = f' href="{escape(href, quote=True)}" target="_blank" rel="noopener noreferrer"'
        self.stack.append(tag)
        self.out.append(f"<{tag}{extra}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        tag = ALIASES.get(tag, tag)
        if self.skip or tag not in self.stack:
            return
        while self.stack:
            top = self.stack.pop()
            self.out.append(f"</{top}>")
            if top == tag:
                break

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def close_all(self) -> str:
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def clean(html: str) -> str:
    parser = _Clean()
    parser.feed(html)
    parser.close()
    return parser.close_all().strip()


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain(html: str) -> str:
    """Tekst bez znaczników (do sprawdzenia, czy komentarz nie jest pusty)."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    return "".join(parser.parts).strip()
