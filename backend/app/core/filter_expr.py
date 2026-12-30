# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyrażenie filtra rekordów: drzewo grup I/LUB z warunkami ``{field, op, value}``.

Jeden format dla kroków procesu, komponentów stron, listy rekordów i narzędzi budowniczego. Dawny zapis
(płaska lista warunków z ``group``: ta sama liczba > 0 łączy warunki w LUB) wczytuje się bez zmian znaczenia,
a zapis zawsze idzie w nowym formacie. Limity: głębokość 4, do 50 warunków.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Op = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains"]
Join = Literal["and", "or"]
MAX_DEPTH = 4
MAX_CONDITIONS = 50


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(default="", max_length=40)
    op: Op = "eq"
    value: Any = None


class FilterGroup(BaseModel):
    """Grupa warunków: ``and`` (wszystkie) albo ``or`` (wystarczy jeden). Pusta grupa nie filtruje."""

    model_config = ConfigDict(extra="forbid")

    op: Join = "and"
    items: list[Condition | FilterGroup] = Field(default_factory=list, max_length=MAX_CONDITIONS)

    @model_validator(mode="before")
    @classmethod
    def _legacy(cls, data: Any) -> Any:
        return from_legacy(data) if isinstance(data, list) else data

    @model_validator(mode="after")
    def _limits(self) -> FilterGroup:
        if _depth(self) > MAX_DEPTH:
            raise ValueError(f"Filtr może mieć najwyżej {MAX_DEPTH} poziomy grup")
        if sum(1 for _ in conditions(self)) > MAX_CONDITIONS:
            raise ValueError(f"Filtr może mieć najwyżej {MAX_CONDITIONS} warunków")
        return self

    @property
    def empty(self) -> bool:
        return next(conditions(self), None) is None


def from_legacy(items: list[Any]) -> dict[str, Any]:
    """Płaska lista z ``group`` jako drzewo: warunki bez grupy łączy I, grupa o tym samym numerze to LUB."""
    out: list[Any] = []
    groups: dict[int, list[Any]] = {}
    for raw in items:
        if not isinstance(raw, dict):
            out.append(raw)  # walidacja Condition zgłosi błąd formatu
            continue
        item = {k: v for k, v in raw.items() if k != "group"}
        group = raw.get("group") or 0
        if isinstance(group, int) and group > 0:
            if group not in groups:
                groups[group] = []
                out.append({"op": "or", "items": groups[group]})
            groups[group].append(item)
        else:
            out.append(item)
    return {"op": "and", "items": out}


def _depth(g: FilterGroup) -> int:
    return 1 + max((_depth(i) for i in g.items if isinstance(i, FilterGroup)), default=0)


def conditions(g: FilterGroup) -> Iterator[Condition]:
    for i in g.items:
        if isinstance(i, FilterGroup):
            yield from conditions(i)
        else:
            yield i


def map_conditions(
    g: FilterGroup, fn: Callable[[Condition], Condition | FilterGroup | None]
) -> FilterGroup:
    """Kopia drzewa z warunkami zmienionymi przez ``fn`` (``None`` usuwa warunek, puste grupy znikają)."""
    items: list[Condition | FilterGroup] = []
    for i in g.items:
        if isinstance(i, FilterGroup):
            sub = map_conditions(i, fn)
            if sub.items:
                items.append(sub)
        elif (c := fn(i)) is not None:
            items.append(c)
    return FilterGroup.model_construct(op=g.op, items=items)


def evaluate(g: FilterGroup, test: Callable[[Condition], bool]) -> bool:
    """Wartość wyrażenia dla jednego rekordu (pusta grupa jest prawdziwa)."""
    if not g.items:
        return True
    results = (evaluate(i, test) if isinstance(i, FilterGroup) else test(i) for i in g.items)
    return all(results) if g.op == "and" else any(results)


def parse(raw: Any) -> FilterGroup:
    """Drzewo albo dawna lista (``None`` = brak filtra)."""
    if raw is None:
        return FilterGroup()
    if isinstance(raw, FilterGroup):
        return raw
    return FilterGroup.model_validate(raw)
