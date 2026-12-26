# SPDX-License-Identifier: LicenseRef-ABPM
"""Przewidywanie decyzji człowieka z historii tego samego kroku. Zwykły kod, bez AI, bazy i zegara.

Model to drzewo o najwyżej trzech warunkach, więc każde przewidywanie da się przeczytać: „kwota do 200, stały klient”.
Ta sama funkcja ``predict`` liczy na bieżąco i wstecz, więc oba wyniki znaczą to samo.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

Value = bool | float | str
#: przyjęte bez zmian, przyjęte po zmianach człowieka, odrzucone
OUTCOMES = ("approve", "changed", "reject")

#: poniżej tylu decyzji (zbiorcza liczy się raz) nie ma przewidywania
MIN_HISTORY = 5
#: ile decyzji musi zostać po każdej stronie warunku
MIN_LEAF = 10
MAX_DEPTH = 3
#: najmniejszy zysk warunku w teście G (jeden stopień swobody, p = 0,001), żeby nie dzielić na szumie
MIN_GAIN = 10.83
#: z ilu ostatnich decyzji uczy się model i co ile nowych uczy się od nowa
MAX_HISTORY = 500
REFIT = 10
_MAX_CUTS = 8
_ROUND = (1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0)
_MAX_VALUES = 20

#: jednostronny poziom ufności dolnej granicy
ALPHA = 0.05
#: mniejsza próba nie dostaje procentu
MIN_SAMPLE = 30


@dataclass(frozen=True)
class Feature:
    """Cecha sprawy. ``label`` to etykieta pola, a dla cech systemowych jest pusta (nazwę zna ekran)."""

    key: str
    label: str
    value: Value
    #: etykieta wybranej opcji
    text: str = ""


@dataclass(frozen=True)
class Case:
    """Sprawa w chwili utworzenia zadania."""

    id: str
    at: datetime
    features: Mapping[str, Feature]


@dataclass(frozen=True)
class Decided:
    """Rozstrzygnięta sprawa."""

    case: Case
    done: datetime
    outcome: str
    #: decyzja zbiorcza, do której należała
    batch: str | None = None


@dataclass(frozen=True)
class Condition:
    key: str
    label: str
    #: le (do), gt (powyżej albo brak), is, not
    op: str
    value: Value
    text: str = ""

    def holds(self, case: Case) -> bool:
        found = case.features.get(self.key)
        value = found.value if found else None
        if self.op in ("le", "gt"):
            low = _number(value) and value <= self.value  # type: ignore[operator]
            return low if self.op == "le" else not low
        same = value is not None and type(value) is type(self.value) and value == self.value
        return same if self.op == "is" else not same

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "op": self.op,
            "value": self.value,
            "text": self.text,
        }


@dataclass(frozen=True)
class Prediction:
    #: przewidywana decyzja, ``None`` = za mało historii
    outcome: str | None
    #: „zawsze najczęstsza decyzja” z tej samej historii
    baseline: str | None
    rule: tuple[Condition, ...] = ()
    #: z ilu decyzji pochodzi (przed ważeniem zbiorczych)
    learned_from: int = 0


@dataclass
class _Node:
    counts: dict[str, float] = field(default_factory=dict)
    test: Condition | None = None
    other: Condition | None = None
    yes: _Node | None = None
    no: _Node | None = None


_Row = tuple[Case, str, float]


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _weights(history: Sequence[Decided]) -> list[_Row]:
    """Decyzja zbiorcza waży tyle co jedna, niezależnie od liczby spraw."""
    size = Counter(d.batch for d in history if d.batch)
    return [(d.case, d.outcome, 1 / size[d.batch] if d.batch else 1.0) for d in history]


def _count(rows: Sequence[_Row]) -> dict[str, float]:
    out: dict[str, float] = {}
    for _case, outcome, weight in rows:
        out[outcome] = out.get(outcome, 0.0) + weight
    return out


def _top(counts: Mapping[str, float]) -> str:
    """Najczęstsza decyzja. Przy remisie ta, która zostawia sprawę człowiekowi."""
    order = {name: n for n, name in enumerate(("reject", "changed", "approve"))}
    return min(counts, key=lambda k: (-round(counts[k], 6), order.get(k, -1)))


def _entropy(counts: Mapping[str, float]) -> float:
    total = sum(counts.values())
    return -sum(n * math.log(n / total) for n in counts.values() if n > 0)


def nice(value: float) -> float:
    """Najbliższy okrągły próg, żeby przedział się nie przesuwał po każdej decyzji."""
    if value == 0:
        return 0.0
    size = 10.0 ** math.floor(math.log10(abs(value)))
    best = min(_ROUND, key=lambda m: (abs(abs(value) / size - m), m))
    return math.copysign(float(f"{best * size:.12g}"), value)


def _candidates(rows: Sequence[_Row]) -> list[tuple[Condition, Condition]]:
    seen: dict[str, list[Feature]] = {}
    for case, _outcome, _weight in rows:
        for key, found in case.features.items():
            seen.setdefault(key, []).append(found)
    out: list[tuple[Condition, Condition]] = []
    for key in sorted(seen):
        numbers = sorted(float(f.value) for f in seen[key] if _number(f.value))
        label = seen[key][-1].label
        if numbers and numbers[0] != numbers[-1]:
            picks = {
                nice(numbers[len(numbers) * n // (_MAX_CUTS + 1)]) for n in range(1, _MAX_CUTS + 1)
            }
            out += [
                (Condition(key, label, "le", cut), Condition(key, label, "gt", cut))
                for cut in sorted(picks)
            ]
        kinds: Counter[tuple[str, Value]] = Counter()
        texts: dict[tuple[str, Value], str] = {}
        for f in seen[key]:
            if not _number(f.value):
                kind = (type(f.value).__name__, f.value)
                kinds[kind] += 1
                texts[kind] = f.text
        ranked = sorted(kinds, key=lambda k: (-kinds[k], str(k)))[:_MAX_VALUES]
        if len(ranked) == 2 and not any(isinstance(k[1], bool) for k in ranked):
            ranked = [
                min(ranked, key=str)
            ]  # dwie wartości to jedno pytanie, zawsze tak samo zadane
        for kind in ranked:
            if kind[1] is False:
                continue  # „nie” to druga strona warunku „tak”
            args = (kind[1], texts[kind])
            out.append((Condition(key, label, "is", *args), Condition(key, label, "not", *args)))
    return out


def _grow(rows: list[_Row], depth: int) -> _Node:
    node = _Node(_count(rows))
    if depth == 0 or len(node.counts) < 2 or sum(node.counts.values()) < 2 * MIN_LEAF:
        return node
    best = MIN_GAIN
    before = _entropy(node.counts)
    for test, other in _candidates(rows):
        yes = [r for r in rows if test.holds(r[0])]
        no = [r for r in rows if not test.holds(r[0])]
        left, right = _count(yes), _count(no)
        if min(sum(left.values()), sum(right.values())) < MIN_LEAF - 1e-9:
            continue
        gain = 2 * (before - _entropy(left) - _entropy(right))
        if gain > best + 1e-9:
            best, node.test, node.other = gain, test, other
    if node.test is not None:
        node.yes = _grow([r for r in rows if node.test.holds(r[0])], depth - 1)
        node.no = _grow([r for r in rows if not node.test.holds(r[0])], depth - 1)
    return node


def training_window(known: int) -> tuple[int, int]:
    """Które z ``known`` decyzji (od najstarszej) uczą model. Po 50 uczy się co ``REFIT`` decyzji."""
    end = known if known < 50 else known - known % REFIT
    return max(0, end - MAX_HISTORY), end


class Model:
    def __init__(self, history: Sequence[Decided]) -> None:
        rows = _weights(history)
        self.size = len(rows)
        self.root = _grow(rows, MAX_DEPTH)

    def predict(self, case: Case) -> Prediction:
        if sum(self.root.counts.values()) < MIN_HISTORY - 1e-9:
            return Prediction(None, None, (), self.size)
        node, rule = self.root, []
        while node.test is not None and node.other is not None:
            hit = node.test.holds(case)
            rule.append(node.test if hit else node.other)
            following = node.yes if hit else node.no
            assert following is not None
            node = following
        return Prediction(_top(node.counts), _top(self.root.counts), _tidy(rule), self.size)


def _tidy(rule: Sequence[Condition]) -> tuple[Condition, ...]:
    """Jeden zapis tego samego przedziału: bez warunków, które już wynikają z innych, w stałej kolejności."""
    kept: dict[tuple[str, str, str], Condition] = {}
    for c in rule:
        slot = (c.key, c.op, "" if c.op in ("le", "gt") else str(c.value))
        old = kept.get(slot)
        if old is None or (c.op == "le" and c.value < old.value):  # type: ignore[operator]
            kept[slot] = c
        elif c.op == "gt" and c.value > old.value:  # type: ignore[operator]
            kept[slot] = c
    return tuple(kept[slot] for slot in sorted(kept))


def by_time(history: Sequence[Decided]) -> list[Decided]:
    return sorted(history, key=lambda d: (d.done, d.case.id))


def replay(history: Sequence[Decided]) -> list[tuple[Decided, Prediction]]:
    """Symulacja wstecz: każda sprawa widzi tylko decyzje zamknięte przed jej utworzeniem."""
    ordered = by_time(history)
    times = [d.done for d in ordered]
    models: dict[tuple[int, int], Model] = {}
    out = []
    for item in sorted(ordered, key=lambda d: (d.case.at, d.case.id)):
        window = training_window(bisect_left(times, item.case.at))
        if window not in models:
            models[window] = Model(ordered[window[0] : window[1]])
        out.append((item, models[window].predict(item.case)))
    return out


# ---------------------------------------------------------------- przedział ufności


def _tail(hits: int, total: int, p: float) -> float:
    """P(X >= hits) dla rozkładu dwumianowego."""
    logs = [
        math.lgamma(total + 1)
        - math.lgamma(k + 1)
        - math.lgamma(total - k + 1)
        + k * math.log(p)
        + (total - k) * math.log1p(-p)
        for k in range(hits, total + 1)
    ]
    top = max(logs)
    return math.exp(top) * math.fsum(math.exp(x - top) for x in logs)


def lower_bound(hits: int, total: int) -> float:
    """Dolna granica Cloppera i Pearsona, jednostronna 95 %. Dokładna także przy 100 % zgodności."""
    if total <= 0 or hits <= 0:
        return 0.0
    if hits >= total:
        return float(ALPHA ** (1 / total))
    low, high = 0.0, hits / total
    for _ in range(50):
        mid = (low + high) / 2
        if _tail(hits, total, mid) < ALPHA:
            low = mid
        else:
            high = mid
    return low


def needed(target: float) -> int:
    """Ile zgodnych decyzji z rzędu potrzeba, żeby dolna granica doszła do progu."""
    return max(MIN_SAMPLE, math.ceil(math.log(ALPHA) / math.log(target) - 1e-9))
