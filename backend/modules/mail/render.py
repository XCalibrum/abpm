# SPDX-License-Identifier: LicenseRef-ABPM
"""Gotowa wiadomość: Markdown na HTML i tekst, ramka na tabelach ze stylami w elementach (Outlook).

Surowy HTML z treści nie przechodzi, a wartości wstawek (np. nazwa gościa) trafiają do wiadomości dopiero po
zamianie Markdown, jako zwykły tekst. Grafiki jadą w wiadomości (``cid:``), a nie z adresu.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

from modules.mail.design import Design
from modules.mail.templates import PLACEHOLDER, TEMPLATES, Template, Text, canonical, missing

#: większe albo w innym formacie pomijamy (Outlook nie pokazuje WEBP i SVG)
MAX_IMAGE_BYTES = 1024 * 1024
IMAGE_TYPES = ("image/png", "image/jpeg", "image/gif")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u200e\u200f\u202a-\u202e\u2066-\u2069]+")
_SENTINEL = re.compile(r"zzxbpm(\d+)zz")
_HREF = re.compile(r'href="([^"]*)"')
_FONT = "font-family:'Segoe UI',Arial,Helvetica,sans-serif"
_STYLES = {
    "paragraph_open": "margin:0 0 14px 0;line-height:1.55",
    "bullet_list_open": "margin:0 0 14px 0;padding-left:22px;line-height:1.55",
    "ordered_list_open": "margin:0 0 14px 0;padding-left:22px;line-height:1.55",
    "blockquote_open": "margin:0 0 14px 0;padding-left:12px;border-left:3px solid #d0d5dd",
    "fence": "white-space:pre-wrap;margin:0 0 14px 0",
    "code_block": "white-space:pre-wrap;margin:0 0 14px 0",
}
_HEADINGS = {"h1": "22px", "h2": "19px", "h3": "16px"}
_DARK = (
    ".x-bg{background:#101317!important}"
    ".x-card{background:#1a1f26!important;border-color:#2c333d!important}"
    ".x-text,.x-text h1,.x-text h2,.x-text h3,.x-text p,.x-text li,.x-text td{color:#e6e9ee!important}"
    ".x-text a{color:#8ab4f8!important}"
    ".x-text a.x-btn{color:inherit!important}"
    ".x-muted,.x-muted p,.x-muted li,.x-muted a{color:#9aa4b2!important}"
    ".x-muted{border-color:#2c333d!important}"
    ".x-code{background:#262d37!important}"
    ".x-logo{background:#ffffff!important;border-radius:8px;padding:6px 10px}"
)


@dataclass(frozen=True)
class Picture:
    data: bytes
    content_type: str
    width: int = 0
    height: int = 0

    @property
    def usable(self) -> bool:
        return 0 < len(self.data) <= MAX_IMAGE_BYTES and self.content_type in IMAGE_TYPES


@dataclass(frozen=True)
class Rich:
    """Wersja HTML obok tekstu i obrazki, do których się odwołuje (``cid`` → obrazek)."""

    html: str
    images: tuple[tuple[str, Picture], ...] = ()


@dataclass(frozen=True)
class Composed:
    subject: str
    text: str
    rich: Rich

    def preview_html(self) -> str:
        """Ten sam HTML z obrazkami w adresach ``data:``, do podglądu w przeglądarce."""
        out = self.rich.html
        for cid, picture in self.rich.images:
            encoded = base64.b64encode(picture.data).decode("ascii")
            out = out.replace(f"cid:{cid}", f"data:{picture.content_type};base64,{encoded}")
        return out


def one_line(value: str, limit: int = 300) -> str:
    return _CONTROL.sub(" ", str(value)).strip()[:limit]


def _markdown() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False, "breaks": True}).disable(["image"])


class _Values:
    """Wstawki zamienione na znaczniki na czas przetwarzania Markdown."""

    def __init__(self, values: dict[str, str]) -> None:
        self.names = list(values)
        self.values = [one_line(v, 2000 if k == "link" else 300) for k, v in values.items()]

    def hide(self, source: str) -> str:
        def mark(match: re.Match[str]) -> str:
            name = canonical(match.group(1))
            return f"zzxbpm{self.names.index(name)}zz" if name in self.names else match.group(0)

        return PLACEHOLDER.sub(mark, _SENTINEL.sub("", source))

    def plain(self, text: str) -> str:
        return _SENTINEL.sub(lambda m: self.values[int(m.group(1))], text)

    def alone(self, text: str) -> str:
        """Nazwa wstawki, gdy akapit składa się tylko z niej (z wyróżnieniem lub bez)."""
        match = _SENTINEL.fullmatch(text.strip().strip("*_`").strip())
        return self.names[int(match.group(1))] if match else ""

    def value(self, name: str) -> str:
        return self.values[self.names.index(name)] if name in self.names else ""

    def markup(self, rendered: str) -> str:
        def address(match: re.Match[str]) -> str:
            target = match.group(1)
            found = _SENTINEL.search(target)
            if not found:
                return match.group(0)
            # w adresie wolno wstawić tylko {link}: nazwa gościa nie może stać się odnośnikiem
            safe = _web(self.value("link")) if self.names[int(found.group(1))] == "link" else ""
            return f'href="{html.escape(safe or "#")}"'

        return _SENTINEL.sub(
            lambda m: html.escape(self.values[int(m.group(1))]), _HREF.sub(address, rendered)
        )


def _web(url: str) -> str:
    return url if urlsplit(url).scheme in ("http", "https", "mailto") else ""


def _ink(color: str) -> str:
    """Czarny albo biały napis na tym tle."""
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "#111111" if (r * 299 + g * 587 + b * 114) / 1000 > 150 else "#ffffff"


def _button(url: str, label: str, color: str) -> str:
    href = html.escape(url)
    ink = _ink(color)
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:6px 0 8px 0"><tr>'
        f'<td bgcolor="{color}" style="background:{color};border-radius:8px;color:{ink}">'
        f'<a class="x-btn" href="{href}" style="display:inline-block;padding:12px 26px;{_FONT};font-size:15px;'
        f'font-weight:bold;color:{ink};text-decoration:none">{html.escape(label)}</a></td></tr></table>'
        f'<p class="x-muted" style="margin:0 0 16px 0;font-size:12px;color:#667085;word-break:break-all">'
        f"{href}</p>"
    )


def _code(code: str) -> str:
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:6px 0 16px 0"><tr>'
        '<td class="x-code" bgcolor="#f2f4f7" style="background:#f2f4f7;border-radius:8px;padding:14px 22px;'
        "font-family:Consolas,'Courier New',monospace;font-size:28px;font-weight:bold;letter-spacing:4px\">"
        f"{html.escape(code)}</td></tr></table>"
    )


def _html(source: str, values: _Values, color: str, button: str) -> str:
    md = _markdown()
    tokens = md.parse(values.hide(source))
    blocks: list[Token] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type == "paragraph_open" and token.level == 0 and index + 2 < len(tokens):
            alone = values.alone(tokens[index + 1].content)
            block = ""
            if alone == "kod" and values.value("kod"):
                block = _code(values.value("kod"))
            elif alone == "link" and _web(values.value("link")):
                link = values.value("link")
                label = button or f"{urlsplit(link).hostname or 'XBPM'} →"
                block = _button(link, label, color)
            if block:
                replaced = Token("html_block", "", 0)
                replaced.content = block
                blocks.append(replaced)
                index += 3
                continue
        blocks.append(token)
        index += 1
    for token in blocks:
        if token.type == "heading_open":
            size = _HEADINGS.get(token.tag, "15px")
            token.attrSet("style", f"margin:0 0 14px 0;font-size:{size};line-height:1.3")
        elif style := _STYLES.get(token.type):
            token.attrSet("style", style)
        for child in token.children or []:
            if child.type == "link_open":
                child.attrSet("style", f"color:{color};word-break:break-word")
    return values.markup(md.renderer.render(blocks, md.options, {}))


def _inline_text(children: list[Token]) -> str:
    out: list[str] = []
    link, start = "", 0
    for child in children:
        if child.type in ("text", "code_inline"):
            out.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            out.append("\n")
        elif child.type == "link_open":
            link, start = str(child.attrGet("href") or ""), len(out)
        elif child.type == "link_close":
            if "".join(out[start:]) != link:
                out.append(f" ({link})")
    return "".join(out)


def _plain(source: str, values: _Values) -> str:
    tokens = _markdown().parse(values.hide(source))
    lines: list[str] = []
    lists: list[int] = []
    bullet = ""
    for token in tokens:
        if token.type == "bullet_list_open":
            lists.append(0)
        elif token.type == "ordered_list_open":
            lists.append(int(token.attrGet("start") or 1))
        elif token.type in ("bullet_list_close", "ordered_list_close"):
            lists.pop()
            if not lists:
                lines.append("")
        elif token.type == "list_item_open":
            number = lists[-1]
            bullet = "  " * (len(lists) - 1) + (f"{number}. " if number else "- ")
            if number:
                lists[-1] += 1
        elif token.type in ("inline", "fence", "code_block"):
            text = (
                _inline_text(token.children or [])
                if token.type == "inline"
                else token.content.rstrip()
            )
            lines.append(bullet + text)
            if not lists:
                lines.append("")
            bullet = ""
    return values.plain("\n".join(lines).strip())


def _frame(
    content: str,
    footer: str,
    design: Design,
    logo: Picture | None,
    header: Picture | None,
    lang: str,
    theme: str,
) -> Rich:
    """``theme``: puste = według klienta poczty, ``dark`` i ``light`` wymuszają wygląd w podglądzie."""
    images: list[tuple[str, Picture]] = []
    rows = [
        f'<tr><td height="5" bgcolor="{design.color}" style="height:5px;line-height:5px;font-size:0;'
        f'background:{design.color};border-radius:12px 12px 0 0">&nbsp;</td></tr>'
    ]
    if header and header.usable:
        images.append(("header@xbpm", header))
        rows.append(
            '<tr><td style="padding:0;font-size:0;line-height:0"><img src="cid:header@xbpm" width="600" alt="" '
            'style="display:block;width:100%;max-width:600px;height:auto;border:0"></td></tr>'
        )
    if logo and logo.usable:
        images.append(("logo@xbpm", logo))
        height = min(48, logo.height or 48)
        width = round(logo.width * height / logo.height) if logo.width and logo.height else 0
        if width > 260:
            height, width = round(height * 260 / width), 260
        size = f'height="{height}"' + (f' width="{width}"' if width else "")
        rows.append(
            '<tr><td style="padding:22px 28px 0 28px"><img class="x-logo" src="cid:logo@xbpm" alt="" '
            f'{size} style="display:block;border:0;max-width:100%"></td></tr>'
        )
    rows.append(
        f'<tr><td class="x-text" style="padding:24px 28px 10px 28px;{_FONT};font-size:15px;color:#1d2430;'
        f'word-wrap:break-word;overflow-wrap:anywhere">{content}</td></tr>'
    )
    if footer:
        rows.append(
            f'<tr><td class="x-muted" style="padding:14px 28px 18px 28px;border-top:1px solid #e4e7ec;{_FONT};'
            f'font-size:12px;color:#667085;overflow-wrap:anywhere">{footer}</td></tr>'
        )
    dark = ""
    if theme == "dark":
        dark = _DARK
    elif theme != "light":
        dark = f"@media (prefers-color-scheme: dark){{{_DARK}}}"
    schemes = theme if theme in ("light", "dark") else "light dark"
    document = (
        f'<!DOCTYPE html><html lang="{html.escape(lang or "pl")}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="color-scheme" content="{schemes}">'
        f'<meta name="supported-color-schemes" content="{schemes}">'
        f"<style>body{{margin:0;padding:0}}{dark}</style></head>"
        '<body class="x-bg" style="margin:0;padding:0;background:#f2f4f7">'
        '<table role="presentation" class="x-bg" width="100%" cellpadding="0" cellspacing="0" bgcolor="#f2f4f7" '
        'style="background:#f2f4f7"><tr><td align="center" style="padding:24px 10px">'
        '<table role="presentation" class="x-card" width="600" cellpadding="0" cellspacing="0" bgcolor="#ffffff" '
        'style="width:100%;max-width:600px;background:#ffffff;border:1px solid #e4e7ec;border-radius:12px;'
        'border-collapse:separate;text-align:left">'
        f"{''.join(rows)}</table></td></tr></table></body></html>"
    )
    return Rich(document, tuple(images))


def pick(
    template: Template,
    design: Design,
    locales: list[str],
    main: str,
    translations: dict[str, dict[str, str]],
) -> tuple[str, Text]:
    """Temat i treść w pierwszym języku z listy, który ma treść. ``translations``: język → pola."""
    custom = design.templates.get(template.key, {})
    for locale in [*dict.fromkeys(x for x in [*locales, main] if x), "en"]:
        own = custom if locale == main else translations.get(locale, {})
        builtin = template.builtin.get(locale)
        body = own.get("body", "")
        # tłumaczenie bez wymaganej wstawki (np. zgubionej przez AI) pomijamy
        if body and missing(template, body):
            body = ""
        if not body and builtin:
            body = builtin.body
        if not body:
            continue
        subject = own.get("subject") or (builtin.subject if builtin else "")
        if not subject:
            subject = custom.get("subject") or template.builtin["en"].subject
        return locale, Text(subject, body, builtin.button if builtin else "")
    return "en", template.builtin["en"]


def footer_for(
    design: Design, locale: str, main: str, translations: dict[str, dict[str, str]]
) -> str:
    if locale == main:
        return design.footer
    return translations.get(locale, {}).get("footer") or design.footer


def compose(
    key: str,
    design: Design,
    values: dict[str, str],
    locales: list[str],
    main: str,
    translations: dict[str, dict[str, str]],
    *,
    logo: Picture | None = None,
    header: Picture | None = None,
    theme: str = "",
) -> Composed:
    """Wiadomość systemowa ``key`` z wartościami wstawek (klucze jak w ``templates.VARIABLES``)."""
    template = TEMPLATES[key]
    locale, text = pick(template, design, locales, main, translations)
    holder = _Values({name: values.get(name, "") for name in template.variables})
    if "nazwa" in template.variables and not values.get("nazwa"):
        # bez nazwy zostaje samo powitanie: „Dzień dobry!” zamiast „Dzień dobry, !”
        text = replace(
            text, body=re.sub(r",[ \t]*\{(nazwa|name)\}(?=!)", "", text.body, flags=re.I)
        )
    footer = footer_for(design, locale, main, translations)
    body_text = _plain(text.body, holder)
    footer_text = _plain(footer, holder) if footer else ""
    rich = _frame(
        _html(text.body, holder, design.color, text.button),
        _html(footer, holder, design.color, "") if footer else "",
        design,
        logo,
        header,
        locale,
        theme,
    )
    subject = one_line(holder.plain(holder.hide(text.subject)), 200)
    plain = f"{body_text}\n" + (f"\n-- \n{footer_text}\n" if footer_text else "")
    return Composed(subject, plain, rich)


class _Strip(HTMLParser):
    BLOCKS = frozenset({"p", "br", "div", "tr", "li", "h1", "h2", "h3", "h4", "table", "ul", "ol"})

    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []
        self.hidden = 0
        self.href = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("style", "script", "title"):
            self.hidden += 1
        elif tag == "a":
            self.href = dict(attrs).get("href") or ""
        elif tag in self.BLOCKS:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script", "title"):
            self.hidden = max(0, self.hidden - 1)
        elif tag == "a" and self.href:
            self.out.append(f" ({self.href})")
            self.href = ""

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.out.append(data)


def wrap(
    body: str,
    design: Design,
    main: str,
    *,
    is_html: bool,
    logo: Picture | None = None,
    header: Picture | None = None,
) -> tuple[str, Rich]:
    """Cudza treść (wiadomość agenta) w ramce systemu ze stopką. Zwraca wersję tekstową i HTML."""
    if is_html:
        inner = re.search(r"<body[^>]*>(.*)</body>", body, re.IGNORECASE | re.DOTALL)
        content = inner.group(1) if inner else body
        parser = _Strip()
        parser.feed(body)
        parser.close()
        text = re.sub(r"\n\s*\n+", "\n\n", "".join(parser.out)).strip()
    else:
        content = "".join(
            f'<p style="{_STYLES["paragraph_open"]}">{html.escape(part).replace(chr(10), "<br>")}</p>'
            for part in re.split(r"\n\s*\n", body.replace("\r\n", "\n").strip())
        )
        text = body.strip()
    holder = _Values({})
    footer = design.footer
    if footer:
        text = f"{text}\n\n-- \n{_plain(footer, holder)}"
    rich = _frame(
        content,
        _html(footer, holder, design.color, "") if footer else "",
        design,
        logo,
        header,
        main,
        "",
    )
    return f"{text}\n", rich


def sample_values(locale: str, app_url: str) -> dict[str, Any]:
    """Zmyślone wartości do podglądu i próby."""
    english = locale != "pl"
    return {
        "nazwa": "Jane Sample" if english else "Jan Przykładowy",
        "login": "jan.przykladowy@firma.test",
        "usługa": "Visit booking" if english else "Rezerwacja wizyty",
        "kod": "K7MP-4XQ9",
        "link": f"{app_url or 'https://xbpm.firma.test'}/public/preview",
        "ważny do": "31 Dec 2026, 14:00" if english else "31.12.2026, 14:00",
    }
