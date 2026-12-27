# SPDX-License-Identifier: LicenseRef-ABPM
"""Filtr po polu bez indeksu liczony w SQL na kolumnie JSON (SQLite i PostgreSQL), bez wczytywania rekordów.

Warunek ma dawać dokładnie to samo co ``records._match`` w pamięci. Gdy tego nie da się zagwarantować (pole poufne,
plik, nietypowa wartość warunku), ``clause`` zwraca ``None`` i filtr zostaje po stronie Pythona.
"""

from __future__ import annotations

import operator
from typing import Any

from sqlalchemy import (
    JSON,
    ColumnElement,
    Float,
    Text,
    and_,
    case,
    cast,
    collate,
    false,
    func,
    literal,
    literal_column,
    not_,
    or_,
    select,
    true,
)

from app.core.filter_expr import Condition, FilterGroup
from app.core.text import folded
from modules.objects.models import ObjectDef, ObjectRecord

_STRINGS = ("text", "textarea", "date", "choice", "reference")
_COMPARE = {"gt": operator.gt, "gte": operator.ge, "lt": operator.lt, "lte": operator.le}
_SPACES = " \t\r\n"


class _Column:
    """Wartość jednego pola rekordu w SQL danej bazy."""

    def __init__(self, key: str, dialect: str, boolean: bool) -> None:
        self.sqlite = dialect == "sqlite"
        data = ObjectRecord.data
        if self.sqlite:
            self.path = f'$."{key}"'
            raw: Any = func.json_extract(data, self.path)
            kind: Any = func.json_type(data, self.path)
            text: Any = cast(raw, Text)
            if boolean:  # json_extract oddaje 1 i 0
                text = case((kind == "true", "true"), (kind == "false", "false"), else_=text)
            self.text: Any = text
            self.is_number: Any = kind.in_(("integer", "real"))
            self.is_string: Any = kind == "text"
            self.number: Any = case((self.is_number, cast(raw, Float)))
        else:
            self.node: Any = data.op("->", return_type=JSON)(literal(key))
            self.text = data.op("->>", return_type=Text)(literal(key))
            kind = func.json_typeof(self.node)
            self.is_number = kind == "number"
            self.is_string = kind == "string"
            self.number = case((self.is_number, cast(self.text, Float)))
        self.kind = kind

    @property
    def present(self) -> ColumnElement[bool]:
        return and_(self.kind.is_not(None), self.kind != "null")

    def any_item(self, test: Any) -> ColumnElement[bool]:
        """Czy któryś element listy spełnia ``test`` (pole wielokrotnego wyboru)."""
        if self.sqlite:
            items = func.json_each(ObjectRecord.data, self.path).table_valued("value")
            value: Any = items.c.value
        else:
            listed = case(
                (self.kind == "array", self.node),
                (self.present, func.json_build_array(self.node)),
                else_=literal_column("'[]'::json"),
            )
            items = func.json_array_elements_text(listed).table_valued("value")
            value = items.c.value
        return select(literal(1)).select_from(items).where(test(value)).exists()


def _equals(col: _Column, kind: str, value: Any) -> ColumnElement[bool] | None:
    if kind == "boolean" and isinstance(value, int) and not isinstance(value, bool):
        return None  # w Pythonie True == 1
    wanted = str(value).lower()
    options: list[ColumnElement[bool]] = [folded(col.text, wanted) == wanted]
    if kind == "number" and isinstance(value, int | float):
        if isinstance(value, bool):
            return None
        options.append(col.number == float(value))
    elif kind in _STRINGS and isinstance(value, str):
        stripped = value.strip().lower()
        trim = func.trim if col.sqlite else func.btrim
        options.append(folded(trim(col.text, _SPACES), stripped) == stripped)
    return and_(col.present, or_(*options))


def _condition(obj_field: dict[str, Any], c: Condition, dialect: str) -> ColumnElement[bool] | None:
    kind, value = obj_field["type"], c.value
    if obj_field.get("confidential") or kind == "file" or isinstance(value, list | dict):
        return None
    col = _Column(c.field, dialect, kind == "boolean")
    if c.op == "contains":
        needle = str(value or "").lower()
        if kind == "multi":
            if not needle:
                return None
            return col.any_item(lambda v: folded(v, needle).contains(needle, autoescape=True))
        if not needle:
            return true()
        return and_(col.present, folded(col.text, needle).contains(needle, autoescape=True))
    if value is None:
        return None
    if kind == "multi":
        if c.op in ("eq", "ne"):
            if not isinstance(value, str):
                return None
            found = col.any_item(lambda v: v == value)
            return found if c.op == "eq" else not_(found)
        return false()
    if c.op in ("eq", "ne"):
        same = _equals(col, kind, value)
        if same is None or c.op == "eq":
            return same
        # brak wartości spełnia „różne od”, więc porównanie z NULL nie może wypaść z wyniku
        return not_(func.coalesce(same, false()))
    compare = _COMPARE[c.op]
    if kind == "number":
        try:
            right = float(value)
        except (TypeError, ValueError):
            return false()
        return and_(col.is_number, compare(col.number, right))
    if kind in _STRINGS and isinstance(value, str):
        left = col.text if col.sqlite else collate(col.text, "C")  # porządek znaków jak w Pythonie
        return and_(col.is_string, compare(left, value))
    return None


def clause(
    obj: ObjectDef, item: Condition | FilterGroup, dialect: str
) -> ColumnElement[bool] | None:
    """Warunek SQL dla warunku albo całej grupy, ``None``, gdy choć jeden warunek musi liczyć Python."""
    if dialect not in ("sqlite", "postgresql"):
        return None
    if isinstance(item, Condition):
        spec = next((f for f in obj.fields if f["key"] == item.field and not f.get("hidden")), None)
        return None if spec is None else _condition(spec, item, dialect)
    parts = [clause(obj, i, dialect) for i in item.items]
    found = [p for p in parts if p is not None]
    if not parts or len(found) != len(parts):
        return None
    if len(found) == 1:
        return found[0]
    return and_(*found) if item.op == "and" else or_(*found)
