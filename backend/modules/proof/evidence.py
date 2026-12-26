# SPDX-License-Identifier: LicenseRef-ABPM
"""Źródła przebiegu: wyniki narzędzi i dane wejściowe zamienione na zbiór wartości, w którym szuka się atomów."""

from __future__ import annotations

import json
import re
from bisect import bisect_left
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property
from typing import Any

from modules.proof.atoms import Atom, extract

#: ślad ucięcia na końcu napisu: ``bounded_event`` (runtime) albo brama MCP
_CUT = re.compile(r"(?:\n\[ucięto \d+ znaków\]|…\(obcięto\)…?)\Z")
#: parser strumienia ucina wynik tej długości i dopisuje samo „…”
_STREAM_LIMIT = 100_000
#: narzędzia, których odpowiedź powtarza treść napisaną przez agenta, więc niczego nie dowodzi
ECHO_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit", "TodoWrite", "memory_save"})
#: narzędzia, które oddają tekst napisany wcześniej przez agenta: wartość stamtąd nie jest potwierdzona w źródle
AGENT_TOOLS = frozenset({"delegate_to_agent", "memory_search"})
#: maskowanie sekretów w zdarzeniu zdejmuje cudzysłów (``"token": ***``), przez co wynik przestaje być JSON-em
_MASKED = re.compile(r"(:\s*)\*\*\*(?=\s*[,}\]])")
_READ_LINE = re.compile(r"^[ \t]*\d+(?:→|\t)", re.MULTILINE)
#: łączny rozmiar źródeł jednego przebiegu, dalsze traktujemy jak ucięte
MAX_SOURCE_CHARS = 2_000_000
_MAX_NESTING = 3
#: najdłuższy identyfikator szukany w pełnym tekście i liczba takich szukań na raport
_MAX_ID_CHARS = 120
_MAX_ID_SEARCHES = 200


def load_json(text: str) -> Any:
    """JSON z dokładnymi ułamkami (``Decimal``). ``ValueError`` także dla ``NaN`` i zbyt głębokiego zagnieżdżenia."""

    def refuse(name: str) -> Any:
        raise ValueError(name)

    try:
        return json.loads(text, parse_float=Decimal, parse_constant=refuse)
    except RecursionError:
        raise ValueError("zbyt głęboko zagnieżdżony JSON") from None


def usable(number: Decimal) -> bool:
    return number.is_finite() and abs(number.adjusted()) <= 30


@dataclass(frozen=True)
class ToolOutput:
    """Wynik jednego wywołania narzędzia. ``ref`` to ``t1``, ``t2``…: numer nadany przez bramę MCP, a w przebiegach bez
    numerów kolejność wywołań. Puste, gdy brama numeruje, a to wywołanie jej nie przeszło."""

    ref: str
    use_id: str
    name: str
    #: ``None`` = wyniku nie ma w zapisie (przepadł przy przycinaniu albo wywołanie się nie skończyło)
    text: str | None
    is_error: bool = False
    #: ``ref`` nadała brama, więc jest wspólny dla całej sesji agenta
    numbered: bool = False

    @property
    def short_name(self) -> str:
        return self.name.rsplit("__", 1)[-1]

    @property
    def echo(self) -> bool:
        return self.short_name in ECHO_TOOLS

    @property
    def by_agent(self) -> bool:
        return self.short_name in AGENT_TOOLS

    @property
    def cut(self) -> bool:
        if self.text is None or _CUT.search(self.text):
            return True
        return len(self.text) > _STREAM_LIMIT and self.text.endswith("…")

    @property
    def body(self) -> str:
        text = _CUT.sub("", self.text or "")
        return _READ_LINE.sub("", text) if self.name == "Read" else text

    @cached_property
    def data(self) -> Any:
        """Odpowiedź jako JSON albo ``None``, gdy to zwykły tekst lub ucięty fragment."""
        if self.cut or not self.body.lstrip().startswith(("{", "[")):
            return None
        for text in (self.body, _MASKED.sub(r'\1"***"', self.body)):
            try:
                return load_json(text)
            except ValueError:
                continue
        return None

    @property
    def mock(self) -> bool:
        return isinstance(self.data, dict) and self.data.get("mock") is True


@dataclass(frozen=True)
class Hit:
    source: str
    #: zgodne dopiero po zaokrągleniu do dokładności zapisu
    approx: bool = False


class Evidence:
    """Zbiór wartości ze źródeł. Źródło dodane wcześniej wygrywa, gdy ta sama wartość jest w kilku."""

    def __init__(self) -> None:
        self._numbers: dict[Decimal, str] = {}
        self._dates: dict[str, str] = {}
        self._years: dict[Decimal, str] = {}
        self._ids: dict[str, str] = {}
        self._texts: list[tuple[str, str]] = []
        self._sorted: list[Decimal] | None = None
        self._searches = 0
        self._chars = 0
        #: czegoś ze źródeł nie widać, więc brak trafienia nie dowodzi fałszu
        self.incomplete = False

    def add_text(self, source: str, text: str) -> None:
        self._chars += len(text)
        if self._chars > MAX_SOURCE_CHARS:
            self.incomplete = True
            return
        self._texts.append((source, text.casefold()))
        self._sorted = None
        for atom in extract(text):
            for r in atom.readings:
                self._numbers.setdefault(r.value, source)
            for d in atom.dates if atom.kind != "number" else ():
                self._add_date(source, d)
            if atom.compact:
                self._ids.setdefault(atom.compact, source)
                if atom.compact.isdigit():
                    self._add_compact_date(source, atom.compact)
            elif atom.kind == "number" and atom.text.isdigit():
                self._ids.setdefault(atom.text, source)
                self._add_compact_date(source, atom.text)
        for line in text.splitlines():
            if line.count(",") >= 2:  # wiersz CSV: przecinek rozdziela pola, a nie ułamek
                for cell in line.split(","):
                    cell = cell.strip(" \t\"'[](){}")
                    if re.fullmatch(r"-?\d{1,30}(?:\.\d{1,20})?", cell):
                        self._numbers.setdefault(abs(Decimal(cell)), source)

    def _add_date(self, source: str, value: str) -> None:
        self._dates.setdefault(value, source)
        if len(value) == 10:
            self._dates.setdefault(value[5:], source)
            self._dates.setdefault(value[:7], source)
            self._years.setdefault(Decimal(value[:4]), source)

    def _add_compact_date(self, source: str, digits: str) -> None:
        """``20261224`` (zapis wielu systemów ERP) jest też datą."""
        if len(digits) == 8 and digits[:2] in ("19", "20"):
            for atom in extract(f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"):
                for d in atom.dates if atom.kind == "date" else ():
                    self._add_date(source, d)

    def add_value(self, source: str, value: Any, _nesting: int = 0) -> None:
        """Wartość z JSON-a: liczby dokładnie, napisy i nazwy pól jak tekst, JSON w napisie jeszcze raz."""
        texts: list[str] = []
        stack = [value]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                texts += [str(k) for k in item]
                stack += item.values()
            elif isinstance(item, list):
                stack += item
            elif isinstance(item, str):
                inner = None
                if _nesting < _MAX_NESTING and item.lstrip().startswith(("{", "[")):
                    try:
                        inner = load_json(item)
                    except ValueError:
                        inner = None
                if inner is None:
                    texts.append(item)
                else:
                    self.add_value(source, inner, _nesting + 1)
            elif isinstance(item, int | Decimal) and not isinstance(item, bool):
                number = Decimal(item)
                if usable(number):
                    self._numbers.setdefault(abs(number), source)
                    if number == number.to_integral_value():
                        digits = f"{abs(number):.0f}"
                        self._ids.setdefault(digits, source)
                        self._add_compact_date(source, digits)
        self._sorted = None
        if texts:
            self.add_text(source, "\n".join(texts))

    def add_tool(self, tool: ToolOutput) -> None:
        if tool.echo:
            return
        if tool.cut:
            self.incomplete = True
        if tool.data is not None:
            self.add_value(tool.ref, tool.data)
        elif tool.body:
            self.add_text(tool.ref, tool.body)

    def find(self, atom: Atom) -> Hit | None:
        for d in atom.dates:
            if d in self._dates:
                return Hit(self._dates[d])
        if atom.kind == "id":
            return self._find_id(atom)
        for r in atom.readings:
            source = self._numbers.get(r.value) or self._years.get(r.value)
            if source:
                return Hit(source)
        if atom.kind == "number" and len(atom.text) >= 7 and atom.text.isdigit():
            source = self._ids.get(atom.text)
            if source:
                return Hit(source)
        return self._find_rounded(atom)

    def _find_rounded(self, atom: Atom) -> Hit | None:
        """Źródło zaokrąglone do dokładności zapisu. Jedna cyfra znacząca to za mało, pasowałoby prawie wszystko."""
        if self._sorted is None:
            self._sorted = sorted(self._numbers)
        for r in atom.readings:
            if r.value < r.quantum * 10:
                continue
            half = r.quantum / 2
            at = bisect_left(self._sorted, r.value - half)
            if at < len(self._sorted) and self._sorted[at] <= r.value + half:
                return Hit(self._numbers[self._sorted[at]], approx=True)
        return None

    def _find_id(self, atom: Atom) -> Hit | None:
        source = self._ids.get(atom.compact)
        if source:
            return Hit(source)
        if len(atom.text) > _MAX_ID_CHARS:
            return None
        if self._searches >= _MAX_ID_SEARCHES:
            self.incomplete = True
            return None
        self._searches += 1
        # inne separatory albo dłuższy numer w źródle: całe człony, bez dopasowania w środku słowa
        runs = re.findall(r"[^\W_]+", atom.text.casefold())
        pattern = re.compile(
            r"(?<![^\W_])" + r"[\W_]{0,3}".join(map(re.escape, runs)) + r"(?![^\W_])"
        )
        return next((Hit(src) for src, text in self._texts if pattern.search(text)), None)

    def contains_phrase(self, phrase: str) -> bool:
        """Napis występuje w źródle dosłownie, jako całe słowa (wielkość liter i odstępy bez znaczenia)."""
        words = phrase.casefold().split()
        if not words or len(phrase) > 2000:
            return False
        pattern = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)")
        return any(pattern.search(text) for _, text in self._texts)

    def has_number(self, options: Iterable[Decimal]) -> bool:
        return any(abs(n) in self._numbers for n in options)


def gather(
    tools: Iterable[ToolOutput], texts: Iterable[tuple[str, str]], days: Iterable[str] = ()
) -> Evidence:
    """Zbiór źródeł: najpierw narzędzia, potem teksty wejściowe, na końcu dni znane agentowi z kontekstu.
    Bez odpowiedzi innych agentów i pamięci (``AGENT_TOOLS``)."""
    ev = Evidence()
    for tool in tools:
        if not tool.by_agent:
            ev.add_tool(tool)
    for source, text in texts:
        ev.add_text(source, text)
    for day in days:
        ev._add_date("context", day)
    return ev


__all__ = [
    "AGENT_TOOLS",
    "ECHO_TOOLS",
    "Evidence",
    "Hit",
    "ToolOutput",
    "gather",
    "load_json",
    "usable",
]
