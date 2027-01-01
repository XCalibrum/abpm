# SPDX-License-Identifier: LicenseRef-ABPM
"""Formuły reguł walidacji: jedno wyrażenie w składni Pythona na polach rekordu, z własnym interpreterem.

Nazwy to klucze pól, do tego ``is_new``, ``old(pole)``, ``changed(pole)`` i kilka funkcji. Nie ma atrybutów,
indeksów, pętli, potęgowania ani mnożenia tekstów, więc wyrażenie nie może zawiesić serwera. Starlark (krok „Skrypt”)
startuje osobny proces, za drogi na każdy zapis rekordu.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

MAX_CHARS = 1000
MAX_NODES = 200
#: nazwy, które nie są polami
CONSTANTS: dict[str, Any] = {"true": True, "false": False, "null": None}
IS_NEW = "is_new"


class FormulaError(ValueError):
    """Błąd formuły, komunikat dla człowieka."""


def blank(value: Any) -> bool:
    if isinstance(value, str):
        return not value.strip()
    return value is None or value == [] or value == {}


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(_text(value)[:10])
    except ValueError:
        return None


def _days(start: Any, end: Any) -> int | None:
    a, b = _day(start), _day(end)
    return None if a is None or b is None else (b - a).days


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


#: nazwa funkcji → (liczba argumentów, działanie)
FUNCTIONS: dict[str, tuple[int, Callable[..., Any]]] = {
    "blank": (1, blank),
    "len": (1, lambda v: 0 if v is None else len(v) if isinstance(v, str | list) else len(str(v))),
    "lower": (1, lambda v: _text(v).lower()),
    "number": (1, _number),
    "contains": (2, lambda v, part: _text(part).lower() in _text(v).lower()),
    "starts_with": (2, lambda v, part: _text(v).lower().startswith(_text(part).lower())),
    "days": (2, _days),
    "today": (0, lambda: date.today().isoformat()),
    "now": (0, lambda: datetime.now().isoformat(timespec="minutes")),
}
#: funkcje, których argumentem jest nazwa pola
FIELD_FUNCTIONS = ("old", "changed")

_COMPARE: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}
_BINARY: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}


@dataclass(frozen=True)
class Formula:
    tree: ast.expr
    #: klucze pól użyte w wyrażeniu
    names: frozenset[str]


def parse(source: str) -> Formula:
    """Sprawdza składnię i dozwolone konstrukcje. Pola sprawdza wołający (``Formula.names``)."""
    text = " ".join(source.split())
    if not text:
        raise FormulaError("Wpisz formułę.")
    if len(text) > MAX_CHARS:
        raise FormulaError(f"Formuła może mieć najwyżej {MAX_CHARS} znaków.")
    try:
        tree = ast.parse(text, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise FormulaError(
            "Nie rozumiem tej formuły. Sprawdź nawiasy, cudzysłowy i operatory (równość to ==)."
        ) from None
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise FormulaError("Formuła jest zbyt rozbudowana. Podziel ją na kilka reguł.")
    names: set[str] = set()
    _check(tree, names)
    return Formula(tree, frozenset(names))


def _check(node: ast.expr, names: set[str]) -> None:
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, str | int | float | bool | type(None)):
            raise FormulaError("W formule mogą być tylko teksty, liczby i wartości tak/nie.")
        return
    if isinstance(node, ast.Name):
        if node.id not in CONSTANTS and node.id != IS_NEW:
            names.add(node.id)
        return
    if isinstance(node, ast.Call):
        _check_call(node, names)
        return
    children: list[ast.expr]
    if isinstance(node, ast.BoolOp):
        children = node.values
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not | ast.USub):
        children = [node.operand]
    elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        children = [node.left, node.right]
    elif isinstance(node, ast.Compare):
        children = [node.left, *node.comparators]
        if any(isinstance(op, ast.Is | ast.IsNot) for op in node.ops):
            raise FormulaError("Do porównania użyj == albo !=, a puste pole sprawdza blank(pole).")
    elif isinstance(node, ast.IfExp):
        children = [node.test, node.body, node.orelse]
    elif isinstance(node, ast.List | ast.Tuple):
        children = node.elts
    else:
        raise FormulaError("Tej konstrukcji nie można użyć w formule.")
    for child in children:
        _check(child, names)


def _check_call(node: ast.Call, names: set[str]) -> None:
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    known = ", ".join(sorted([*FUNCTIONS, *FIELD_FUNCTIONS]))
    if node.keywords or not name or (name not in FUNCTIONS and name not in FIELD_FUNCTIONS):
        raise FormulaError(f"Nieznana funkcja. Dostępne: {known}.")
    if name in FIELD_FUNCTIONS:
        if len(node.args) != 1 or not isinstance(node.args[0], ast.Name):
            raise FormulaError(f"{name}() przyjmuje nazwę jednego pola, np. {name}(status).")
        names.add(node.args[0].id)
        return
    arity = FUNCTIONS[name][0]
    if len(node.args) != arity:
        raise FormulaError(f"{name}() potrzebuje argumentów: {arity}.")
    for arg in node.args:
        _check(arg, names)


@dataclass(frozen=True)
class Context:
    """Wartości nowe i sprzed zapisu (``before`` = ``None`` dla nowego rekordu)."""

    data: Mapping[str, Any]
    before: Mapping[str, Any] | None


def evaluate(formula: Formula, context: Context) -> bool:
    """Czy warunek jest prawdziwy. Błąd wykonania (np. dzielenie przez zero) to ``FormulaError``."""
    try:
        return bool(_value(formula.tree, context))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
        raise FormulaError(str(exc)) from None


def _value(node: ast.expr, context: Context) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == IS_NEW:
            return context.before is None
        return CONSTANTS[node.id] if node.id in CONSTANTS else context.data.get(node.id)
    if isinstance(node, ast.Call):
        name = node.func.id  # type: ignore[attr-defined]
        if name in FIELD_FUNCTIONS:
            key = node.args[0].id  # type: ignore[attr-defined]
            before = (context.before or {}).get(key)
            if name == "old":
                return before
            return context.before is not None and before != context.data.get(key)
        return FUNCTIONS[name][1](*(_value(a, context) for a in node.args))
    if isinstance(node, ast.BoolOp):
        stop = isinstance(node.op, ast.Or)
        result: Any = not stop
        for child in node.values:
            result = _value(child, context)
            if bool(result) == stop:
                break
        return result
    if isinstance(node, ast.UnaryOp):
        operand = _value(node.operand, context)
        if isinstance(node.op, ast.Not):
            return not operand
        return None if operand is None else -operand
    if isinstance(node, ast.BinOp):
        return _binary(node.op, _value(node.left, context), _value(node.right, context))
    if isinstance(node, ast.Compare):
        left = _value(node.left, context)
        for op, right_node in zip(node.ops, node.comparators, strict=True):
            right = _value(right_node, context)
            if not _compare(op, left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        return _value(node.body if _value(node.test, context) else node.orelse, context)
    return [_value(e, context) for e in node.elts]  # type: ignore[attr-defined]


def _binary(op: ast.operator, left: Any, right: Any) -> Any:
    if left is None or right is None:
        return None  # rachunek na pustym polu nie ma wyniku
    texts = isinstance(left, str) and isinstance(right, str)
    numbers = isinstance(left, int | float) and isinstance(right, int | float)
    if not numbers and not (texts and isinstance(op, ast.Add)):
        raise TypeError("Działać można na liczbach (teksty można tylko łączyć znakiem +).")
    return _BINARY[type(op)](left, right)


def _compare(op: ast.cmpop, left: Any, right: Any) -> bool:
    if isinstance(op, ast.Eq):
        return bool(left == right)
    if isinstance(op, ast.NotEq):
        return bool(left != right)
    if isinstance(op, ast.In | ast.NotIn):
        if right is None:
            found = False
        elif isinstance(right, str):
            found = left is not None and str(left) in right
        else:
            found = left in right
        return found if isinstance(op, ast.In) else not found
    if left is None or right is None:
        return False  # pustego pola nie porównuje się na większe i mniejsze
    return bool(_COMPARE[type(op)](left, right))
