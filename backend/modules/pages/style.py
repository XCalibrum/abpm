# SPDX-License-Identifier: LicenseRef-ABPM
"""Bezpieczny CSS stron (komponent „Style”).

CSS jest **parsowany** (tinycss2, według specyfikacji CSS Syntax) i **składany od nowa** wyłącznie z rzeczy z listy
dozwolonych: reguł, ``@media``, ``@supports``, ``@keyframes``, właściwości i funkcji. Czego tu nie rozumiemy, tego nie
przepisujemy, więc ``@import``, ``url()`` (także przez ``image-set``, ukośniki i komentarze), ``position: fixed`` czy
``</style>`` nie mają którędy przejść. ``clean(css)`` daje postać zapisywaną, ``clean(css, scope)`` postać oddawaną
przeglądarce: selektory zawężone do kontenera strony. Odpowiedź modelu to niezaufane wejście i idzie tą samą drogą.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import tinycss2  # type: ignore[import-untyped]
from tinycss2.serializer import serialize_identifier  # type: ignore[import-untyped]

#: największy CSS jednego komponentu i największa liczba reguł
MAX_CSS = 20_000
MAX_RULES = 400
MAX_Z_INDEX = 100
_MAX_DEPTH = 12
_SCOPE_ID = re.compile(r"^[A-Za-z0-9-]{1,36}$")
_KEYFRAMES_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,39}$")

_FUNCTIONS = frozenset(
    (
        "rgb rgba hsl hsla hwb lab lch oklab oklch color color-mix light-dark var calc min max clamp round abs "
        "linear-gradient radial-gradient conic-gradient repeating-linear-gradient repeating-radial-gradient "
        "repeating-conic-gradient translate translatex translatey translatez translate3d rotate rotatex rotatey "
        "rotatez rotate3d scale scalex scaley scalez scale3d skew skewx skewy matrix matrix3d perspective blur "
        "brightness contrast drop-shadow grayscale hue-rotate invert opacity saturate sepia cubic-bezier steps "
        "linear repeat minmax fit-content"
    ).split()
)

_PROPERTIES = frozenset(
    (
        "color background background-color background-image background-position background-size "
        "background-repeat background-clip background-origin background-attachment background-blend-mode "
        "border border-width border-style border-color border-radius border-top border-right border-bottom "
        "border-left border-image border-collapse border-spacing outline outline-width outline-style "
        "outline-color outline-offset box-shadow box-sizing text-align text-decoration text-decoration-color "
        "text-decoration-style text-decoration-thickness text-transform text-indent text-shadow text-overflow "
        "text-underline-offset text-wrap font font-family font-size font-weight font-style font-variant "
        "font-variant-numeric font-stretch font-feature-settings letter-spacing word-spacing line-height "
        "white-space word-break overflow-wrap word-wrap hyphens vertical-align direction "
        "margin margin-top margin-right margin-bottom margin-left margin-inline margin-block padding "
        "padding-top padding-right padding-bottom padding-left padding-inline padding-block width height "
        "min-width min-height max-width max-height aspect-ratio display flex flex-direction flex-wrap "
        "flex-flow flex-grow flex-shrink flex-basis order grid grid-template grid-template-columns "
        "grid-template-rows grid-template-areas grid-column grid-row grid-area grid-auto-flow "
        "grid-auto-columns grid-auto-rows gap row-gap column-gap columns column-count column-width "
        "column-rule align-items align-content align-self justify-content justify-items justify-self "
        "place-items place-content place-self opacity visibility overflow overflow-x overflow-y position "
        "top right bottom left inset z-index float clear transform transform-origin transform-style "
        "translate rotate scale perspective transition transition-property transition-duration "
        "transition-delay transition-timing-function animation animation-name animation-duration "
        "animation-delay animation-timing-function animation-iteration-count animation-direction "
        "animation-fill-mode animation-play-state filter backdrop-filter mix-blend-mode isolation cursor "
        "pointer-events user-select list-style list-style-type list-style-position object-fit "
        "object-position content quotes counter-reset counter-increment table-layout caption-side "
        "empty-cells accent-color caret-color scrollbar-color scrollbar-width scroll-behavior fill stroke "
        "stroke-width -webkit-line-clamp -webkit-box-orient -webkit-background-clip "
        "-webkit-text-fill-color -webkit-font-smoothing"
    ).split()
)
#: warianty jednostronne (``border-top-color`` itp.)
_SIDES = re.compile(
    r"^border-(top|right|bottom|left)-(width|style|color)$"
    r"|^border-(top|bottom)-(left|right)-radius$"
)
_POSITIONS = frozenset("static relative absolute inherit initial unset revert".split())
_WHITESPACE = ("whitespace", "comment")
_ATTR_OPERATORS = ("=", "~", "|", "^", "$", "*", "~=", "|=", "^=", "$=", "*=")


@dataclass(frozen=True)
class Cleaned:
    css: str
    #: ile fragmentów pominięto jako niedozwolone albo niezrozumiałe
    dropped: int


class _Walker:
    def __init__(self, scope: str | None, keyframes: dict[str, str]) -> None:
        self.scope = scope
        #: nazwa animacji z CSS → nazwa w tej stronie (tylko przy zawężaniu)
        self.keyframes = keyframes
        self.dropped = 0
        self.rules = 0

    # ------------------------------------------------------------------ reguły

    def block(self, rules: Iterable[Any], depth: int = 0) -> list[str]:
        out: list[str] = []
        for rule in rules:
            if rule.type in _WHITESPACE:
                continue
            made = self.rule(rule, depth)
            if made is None:
                self.dropped += 1
            else:
                out.append(made)
        return out

    def rule(self, rule: Any, depth: int) -> str | None:
        self.rules += 1
        if self.rules > MAX_RULES or depth > 2:
            return None
        if rule.type == "qualified-rule":
            selectors = self.selectors(rule.prelude)
            if not selectors:
                return None
            return self.braces(", ".join(selectors), self.declarations(rule.content))
        if rule.type != "at-rule" or rule.content is None:
            return None  # ``@import``, ``@charset``, ``@namespace`` i błędy parsowania
        keyword = rule.lower_at_keyword
        if keyword in ("media", "supports"):
            prelude = self.condition(rule.prelude)
            if not prelude:
                return None
            inner = self.block(
                tinycss2.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True),
                depth + 1,
            )
            return self.braces(f"@{keyword} {prelude}", inner)
        if keyword == "keyframes" and depth == 0:
            return self.frames(rule)
        return None

    @staticmethod
    def braces(head: str, lines: list[str]) -> str | None:
        if not lines:
            return None
        body = "\n".join("  " + line.replace("\n", "\n  ") for line in lines)
        return f"{head} {{\n{body}\n}}"

    def frames(self, rule: Any) -> str | None:
        name = _keyframes_name(rule)
        if name is None:
            return None
        frames: list[str] = []
        for frame in tinycss2.parse_rule_list(
            rule.content, skip_comments=True, skip_whitespace=True
        ):
            steps = self.frame_steps(frame.prelude) if frame.type == "qualified-rule" else None
            made = self.braces(steps, self.declarations(frame.content)) if steps else None
            if made is None:
                self.dropped += 1
            else:
                frames.append(made)
        return self.braces(f"@keyframes {self.keyframes.get(name, name)}", frames)

    @staticmethod
    def frame_steps(prelude: list[Any]) -> str | None:
        steps = []
        for part in _split_commas(prelude):
            if len(part) != 1:
                return None
            t = part[0]
            if t.type == "ident" and t.lower_value in ("from", "to"):
                steps.append(t.lower_value)
            elif t.type == "percentage" and 0 <= t.value <= 100:
                steps.append(t.serialize())
            else:
                return None
        return ", ".join(steps) or None

    def condition(self, prelude: list[Any]) -> str | None:
        """Warunek ``@media`` albo ``@supports``: słowa, liczby i nawiasy, bez funkcji i adresów."""

        def ok(tokens: list[Any], depth: int) -> bool:
            if depth > _MAX_DEPTH:
                return False
            for t in tokens:
                if t.type == "() block":
                    if not ok(t.content, depth + 1):
                        return False
                elif t.type == "literal":
                    if t.value not in (":", ",", "/", ">", "=", "."):
                        return False
                elif t.type not in (*_WHITESPACE, "ident", "number", "dimension", "percentage"):
                    return False
            return True

        if not ok(prelude, 0):
            return None
        return _text(prelude) or None

    # ------------------------------------------------------------------ selektory

    def selectors(self, prelude: list[Any]) -> list[str] | None:
        """Lista selektorów reguły. Jeden niepoprawny odrzuca całą regułę, jak w przeglądarce."""
        out = []
        for part in _split_commas(prelude):
            made = self.selector(part)
            if made is None:
                return None
            out.append(made)
        return out or None

    def selector(self, tokens: list[Any]) -> str | None:
        # podział na człony (compound) i łączniki: spacja, ``>``, ``+``, ``~``
        compounds: list[list[Any]] = [[]]
        joins: list[str] = []
        pending = ""
        for t in tokens:
            if t.type in _WHITESPACE:
                if t.type == "whitespace" and compounds[-1]:
                    pending = pending or " "
                continue
            if t.type == "literal" and t.value in (">", "+", "~"):
                if not compounds[-1] or pending not in ("", " "):
                    return None  # łącznik na początku selektora albo dwa obok siebie
                pending = t.value
                continue
            if pending:
                joins.append(pending)
                compounds.append([])
                pending = ""
            compounds[-1].append(t)
        if pending not in ("", " ") or not compounds[0]:
            return None

        parts: list[tuple[bool, bool, str]] = []  # (to kontener strony, motyw ciemny, reszta)
        for compound in compounds:
            simple = self.compound(compound)
            if simple is None:
                return None
            root = dark = False
            rest = []
            for kind, text in simple:
                if kind == "root":
                    root = True
                elif kind == "dark":
                    dark = True
                else:
                    rest.append(text)
            parts.append((root, dark, "".join(rest)))

        scoped = self.scoped(parts, joins)
        if scoped is None or "<" in scoped:
            return None
        if self.scope is not None:
            return scoped
        out = _text(compounds[0])
        for join, compound in zip(joins, compounds[1:], strict=True):
            out += (" " if join == " " else f" {join} ") + _text(compound)
        return None if "<" in out else out

    def scoped(self, parts: list[tuple[bool, bool, str]], joins: list[str]) -> str | None:
        """Selektor zawężony do kontenera. Przed nim zostaje najwyżej motyw ``.dark``."""

        def ancestor(part: tuple[bool, bool, str]) -> bool:
            # ``html``, ``body``, ``:root``, ``.xpage`` znaczą „cała strona”, samo ``.dark`` to motyw
            return part[0] or (part[1] and not part[2])

        theme = direct = False
        head = ""
        i = 0
        while i < len(parts) and ancestor(parts[i]):
            _, dark, rest = parts[i]
            if rest and rest[0] not in ".#:[":
                return None
            theme = theme or dark
            head += rest
            join = joins[i] if i < len(joins) else ""
            if join in ("+", "~"):
                return None  # rodzeństwo kontenera to już reszta aplikacji
            direct = join == ">"
            i += 1
        if any(root for root, _, _ in parts[i:]):
            return None
        out = (".dark " if theme else "") + (self.scope or "[data-xpage]") + head
        for n in range(i, len(parts)):
            join = (">" if direct else " ") if n == i else joins[n - 1]
            _, dark, rest = parts[n]
            out += (" " if join == " " else f" {join} ") + (".dark" if dark else "") + rest
        return out

    def compound(self, tokens: list[Any]) -> list[tuple[str, str]] | None:
        out: list[tuple[str, str]] = []
        i = 0
        while i < len(tokens):
            t = tokens[i]
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if t.type == "ident":
                if i:
                    return None
                kind = "root" if t.lower_value in ("html", "body") else "other"
                out.append((kind, t.serialize()))
            elif t.type == "hash":
                out.append(("other", t.serialize()))
            elif t.type == "literal" and t.value == "*":
                if i:
                    return None
                out.append(("other", "*"))
            elif t.type == "literal" and t.value == "." and nxt is not None and nxt.type == "ident":
                kind = {"dark": "dark", "xpage": "root"}.get(nxt.value, "other")
                out.append((kind, "." + nxt.serialize()))
                i += 1
            elif t.type == "[] block":
                if not all(
                    x.type in (*_WHITESPACE, "ident", "string", "number")
                    or (x.type == "literal" and x.value in _ATTR_OPERATORS)
                    for x in t.content
                ):
                    return None
                out.append(("other", t.serialize()))
            elif t.type == "literal" and t.value == ":":
                colons = ":"
                if nxt is not None and nxt.type == "literal" and nxt.value == ":":
                    colons, i = "::", i + 1
                    nxt = tokens[i + 1] if i + 1 < len(tokens) else None
                if nxt is None:
                    return None
                if nxt.type == "ident":
                    lower = nxt.lower_value
                    if lower in ("host", "scope"):
                        return None
                    kind = "root" if colons == ":" and lower == "root" else "other"
                    out.append((kind, colons + nxt.serialize()))
                elif nxt.type == "function" and nxt.lower_name in (
                    "not is where has nth-child nth-last-child nth-of-type nth-last-of-type".split()
                ):
                    if not _plain(nxt.arguments):
                        return None
                    out.append(("other", colons + nxt.serialize()))
                else:
                    return None
                i += 1
            else:
                return None
            i += 1
        return out

    # ------------------------------------------------------------------ deklaracje

    def declarations(self, content: list[Any]) -> list[str]:
        out: list[str] = []
        for item in tinycss2.parse_declaration_list(
            content, skip_comments=True, skip_whitespace=True
        ):
            made = self.declaration(item) if item.type == "declaration" else None
            if made is None:
                self.dropped += 1
            else:
                out.append(made)
        return out

    def declaration(self, decl: Any) -> str | None:
        custom = decl.name.startswith("--")
        name = decl.name if custom else decl.lower_name
        if not custom and name not in _PROPERTIES and not _SIDES.match(name):
            return None
        value = [t for t in decl.value if t.type != "comment"]
        if not _safe_value(value, 0):
            return None
        words = [t for t in value if t.type != "whitespace"]
        if name == "position":
            if (
                len(words) != 1
                or words[0].type != "ident"
                or words[0].lower_value not in _POSITIONS
            ):
                return None
        elif name == "z-index":
            if len(words) != 1 or not (
                (words[0].type == "ident" and words[0].lower_value == "auto")
                or (
                    words[0].type == "number"
                    and words[0].is_integer
                    and abs(words[0].int_value) <= MAX_Z_INDEX
                )
            ):
                return None
        elif name in ("animation", "animation-name") and self.keyframes:
            value = [
                tinycss2.ast.IdentToken(0, 0, self.keyframes[t.value])
                if t.type == "ident" and t.value in self.keyframes
                else t
                for t in value
            ]
        text = _text(value)
        prop = serialize_identifier(name)
        if not text or "<" in text or "<" in prop:
            return None
        return f"{prop}: {text}{' !important' if decl.important else ''};"


def _safe_value(tokens: list[Any], depth: int) -> bool:
    if depth > _MAX_DEPTH:
        return False
    for t in tokens:
        if t.type == "function":
            if t.lower_name not in _FUNCTIONS or not _safe_value(t.arguments, depth + 1):
                return False
        elif t.type in ("() block", "[] block"):
            if not _safe_value(t.content, depth + 1):
                return False
        elif t.type in ("error", "url", "at-keyword", "{} block"):
            return False
        elif t.type == "literal" and t.value in ("<", "<!--", "-->", ";", "!"):
            return False
    return True


def _plain(tokens: list[Any], depth: int = 0) -> bool:
    """Argumenty pseudoklasy: bez błędów, adresów i klamer."""
    if depth > _MAX_DEPTH:
        return False
    for t in tokens:
        if t.type in ("error", "url", "at-keyword", "{} block"):
            return False
        if t.type == "function" and not _plain(t.arguments, depth + 1):
            return False
        if t.type in ("() block", "[] block") and not _plain(t.content, depth + 1):
            return False
    return True


def _text(tokens: list[Any]) -> str:
    return str(tinycss2.serialize([t for t in tokens if t.type != "comment"])).strip()


def _split_commas(tokens: list[Any]) -> list[list[Any]]:
    parts: list[list[Any]] = [[]]
    for t in tokens:
        if t.type == "literal" and t.value == ",":
            parts.append([])
        else:
            parts[-1].append(t)
    for part in parts:
        while part and part[0].type in _WHITESPACE:
            part.pop(0)
        while part and part[-1].type in _WHITESPACE:
            part.pop()
    return parts


def _keyframes_name(rule: Any) -> str | None:
    words = [t for t in rule.prelude if t.type not in _WHITESPACE]
    if len(words) != 1 or words[0].type != "ident" or not _KEYFRAMES_NAME.match(words[0].value):
        return None
    return str(words[0].value)


def clean(css: str, scope: str | None = None, *, max_length: int = MAX_CSS) -> Cleaned:
    """Bezpieczna postać CSS. ``scope`` (identyfikator kontenera) zawęża selektory do ``[data-xpage="…"]``.

    ``ValueError``: CSS za długi albo zbyt zagnieżdżony, żeby go czytać.
    """
    if len(css) > max_length:
        raise ValueError(f"Style są za duże (najwyżej {max_length} znaków).")
    if scope is not None and not _SCOPE_ID.match(scope):
        raise ValueError("Zły identyfikator strony.")
    try:
        rules = tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True)
        keyframes: dict[str, str] = {}
        if scope is not None:
            for rule in rules:
                if rule.type == "at-rule" and rule.lower_at_keyword == "keyframes":
                    if name := _keyframes_name(rule):
                        keyframes[name] = f"xp-{scope[:8]}-{name}"
        walker = _Walker(None if scope is None else f'[data-xpage="{scope}"]', keyframes)
        out = walker.block(rules)
    except RecursionError:
        raise ValueError("Style są zbyt zagnieżdżone.") from None
    return Cleaned("\n".join(out), walker.dropped)
