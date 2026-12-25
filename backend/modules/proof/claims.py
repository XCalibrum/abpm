# SPDX-License-Identifier: LicenseRef-ABPM
"""Blok ``abpm-proof``: parser odporny na błędne dane i sprawdzacz twierdzeń. Zwykły kod, bez AI."""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from typing import Any, Literal

from modules.proof.atoms import extract
from modules.proof.evidence import ECHO_TOOLS, Evidence, ToolOutput, load_json, usable

Outcome = Literal["confirmed", "refuted", "unknown", "unchecked", "opinion", "invalid"]
KINDS = ("quote", "calc", "absence", "effect", "opinion")
#: źródło „dane wejściowe” w polu ``from``
INPUT = "input"
MAX_BLOCK_CHARS = 200_000
MAX_CLAIMS = 200
MAX_TEXT = 2000
MAX_EXPR = 500
MAX_SOURCES = 50
_OPEN = re.compile(r"```abpm-proof[ \t]*\r?\n")
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")
_REF = re.compile(r"\s*([^\s:]+)\s*(?::\s*(.*?)\s*)?", re.DOTALL)
#: stałe w wyrażeniu, które nie wnoszą nowej informacji. Każda inna (np. stawka) wymaga źródła
_FREE_CONSTANTS = frozenset(Decimal(n) for n in (0, 1, 2, 100))
_CONTEXT = Context(prec=40, traps=[InvalidOperation, DivisionByZero, Overflow])


@dataclass(frozen=True)
class Claim:
    id: str
    text: str = ""
    kind: str = ""
    sources: tuple[str, ...] = ()
    value: str | int | Decimal | bool | None = None
    expr: str = ""
    #: powód, dla którego wpisu nie da się sprawdzić (kod)
    problem: str = ""


@dataclass(frozen=True)
class Proof:
    found: bool
    claims: tuple[Claim, ...] = ()
    #: ``not_closed`` | ``too_big`` | ``bad_json`` | ``bad_shape`` | ``too_many``
    error: str = ""


@dataclass(frozen=True)
class Verdict:
    claim: Claim
    outcome: Outcome
    reason: str = ""
    #: ``field`` = pole odpowiedzi, ``text`` = wystąpienie w tekście (słabszy dowód), ``calc`` = policzone od nowa
    rank: str = ""
    approx: bool = False
    #: źródło to odpowiedź przykładowa (MOCK), a nie prawdziwy system
    mock: bool = False


def _claim(raw: Any, number: int, seen: set[str]) -> Claim:
    fallback = f"#{number}"
    if not isinstance(raw, dict):
        return Claim(fallback, problem="not_an_object")
    raw_id = raw.get("id")
    text = raw.get("text")
    text = text[:MAX_TEXT] if isinstance(text, str) else ""
    if not isinstance(raw_id, str) or not _ID.fullmatch(raw_id):
        return Claim(fallback, text, problem="bad_id")
    if raw_id in seen:
        return Claim(fallback, text, problem="duplicate_id")
    seen.add(raw_id)
    kind = raw.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        return Claim(raw_id, text, problem="bad_kind")
    sources = raw.get("from", [])
    if isinstance(sources, str):
        sources = [sources]
    if not isinstance(sources, list) or not all(isinstance(x, str) for x in sources):
        return Claim(raw_id, text, kind, problem="bad_from")
    if len(sources) > MAX_SOURCES:
        return Claim(raw_id, text, kind, problem="bad_from")
    value = raw.get("value")
    if isinstance(value, dict | list):
        return Claim(raw_id, text, kind, tuple(sources), problem="bad_value")
    if isinstance(value, int | Decimal) and not isinstance(value, bool):
        if not usable(Decimal(value)):
            return Claim(raw_id, text, kind, tuple(sources), problem="bad_value")
    if isinstance(value, str):
        value = value[:MAX_TEXT]
    expr = raw.get("expr", "")
    if not isinstance(expr, str) or len(expr) > MAX_EXPR:
        return Claim(raw_id, text, kind, tuple(sources), value, problem="bad_expr")
    return Claim(raw_id, text, kind, tuple(sources), value, expr)


def parse_proof(text: str) -> Proof:
    """Ostatni poprawny blok ``abpm-proof`` (agent kończy nim odpowiedź). Nigdy nie rzuca wyjątku."""
    text = text or ""
    starts = [m.end() for m in _OPEN.finditer(text)]
    if not starts:
        return Proof(False)
    error = ""
    for start in reversed(starts[-10:]):
        end = text.find("```", start)
        problem = ""
        data: Any = None
        if end < 0:
            problem = "not_closed"
        elif end - start > MAX_BLOCK_CHARS:
            problem = "too_big"
        else:
            try:
                data = load_json(text[start:end])
            except ValueError:
                problem = "bad_json"
        if not problem:
            items = data.get("claims") if isinstance(data, dict) else None
            if isinstance(items, list):
                seen: set[str] = set()
                claims = tuple(_claim(x, i, seen) for i, x in enumerate(items[:MAX_CLAIMS], 1))
                return Proof(True, claims, "too_many" if len(items) > MAX_CLAIMS else "")
            problem = "bad_shape"
        error = error or problem
    return Proof(True, error=error)


def _numbers(value: Any) -> set[Decimal]:
    """Liczbowe odczyty wartości ze znakiem. Napis liczy się tylko wtedy, gdy jest jedną liczbą (``1 240,50 zł``)."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, int | Decimal):
        return {Decimal(value)} if usable(Decimal(value)) else set()
    if not isinstance(value, str) or len(value) > 100:
        return set()
    atoms = extract(value)
    if len(atoms) != 1 or atoms[0].kind != "number":
        return set()
    rest = value[: atoms[0].start] + value[atoms[0].end :]
    if any(ch.isdigit() for ch in rest) or len(rest.strip()) > 6:
        return set()
    sign = -1 if value[: atoms[0].start].rstrip().endswith(("-", "−")) else 1
    # odczyt procentowy (12% = 0,12) jest dobry do szukania, ale wartość pola porównujemy wprost
    return {
        sign * r.value
        for r in atoms[0].readings
        if r.quantum == atoms[0].readings[0].quantum or r.quantum == 1
    }


def _days(value: Any) -> set[str]:
    if not isinstance(value, str) or len(value) > 60:
        return set()
    atoms = extract(value)
    return set(atoms[0].dates) if len(atoms) == 1 and atoms[0].kind == "date" else set()


def _same(claimed: Any, actual: Any) -> bool:
    if isinstance(claimed, bool) or isinstance(actual, bool):
        return claimed is actual
    if not isinstance(claimed, str) or not isinstance(actual, str):
        return bool(_numbers(claimed) & _numbers(actual))
    if " ".join(claimed.casefold().split()) == " ".join(actual.casefold().split()):
        return True
    return bool(_days(claimed) & _days(actual))


_MISSING = object()


def _resolve(data: Any, path: str) -> Any:
    """Wartość pod ścieżką ``items[0].total`` albo ``items.0.total``. Brak to ``_MISSING``, bo ``null`` też jest wartością."""
    cur = data
    for part in re.sub(r"\[(\d+)\]", r".\1", path).strip(".").split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isascii() and part.isdigit() and len(part) < 9:
            if int(part) >= len(cur):
                return _MISSING
            cur = cur[int(part)]
        else:
            return _MISSING
    return cur


def _at_path(data: Any, path: str) -> Any:
    """Ścieżka od korzenia odpowiedzi albo od treści pod ``data`` (tak bramka XBPM opakowuje wynik usługi)."""
    found = _resolve(data, path)
    if found is _MISSING and isinstance(data, dict):
        for wrapper in ("data", "error"):
            if wrapper in data:
                found = _resolve(data[wrapper], path)
                if found is not _MISSING:
                    break
    return found


def _calc(expr: str, names: Callable[[str], Decimal]) -> tuple[Decimal, set[Decimal]]:
    """Wynik wyrażenia i użyte stałe. Dozwolone tylko: + - * /, nawiasy, liczby, identyfikatory twierdzeń,
    ``round``, ``sum``, ``min``, ``max``, ``abs``. Drzewo jest chodzone ręcznie, nic nie jest wykonywane."""
    constants: set[Decimal] = set()

    def walk(node: ast.expr) -> Decimal:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, int | float):
                raise ValueError("stała")
            number = Decimal(repr(node.value))
            if not usable(number):
                raise ValueError("stała")
            constants.add(number)
            return number
        if isinstance(node, ast.Name):
            return names(node.id)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            inner = walk(node.operand)
            return -inner if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp):
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return _CONTEXT.add(left, right)
            if isinstance(node.op, ast.Sub):
                return _CONTEXT.subtract(left, right)
            if isinstance(node.op, ast.Mult):
                return _CONTEXT.multiply(left, right)
            if isinstance(node.op, ast.Div):
                return _CONTEXT.divide(left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return call(node.func.id, node.args)
        raise ValueError("niedozwolone wyrażenie")

    def call(name: str, args: list[ast.expr]) -> Decimal:
        if name == "round" and len(args) in (1, 2):
            digits = 0
            if len(args) == 2:
                raw = args[1]
                if not isinstance(raw, ast.Constant) or type(raw.value) is not int:
                    raise ValueError("round")
                digits = raw.value
            if not 0 <= digits <= 10:
                raise ValueError("round")
            return _rounded(walk(args[0]), digits)
        if len(args) == 1 and isinstance(args[0], ast.List | ast.Tuple):
            args = args[0].elts
        items = [walk(a) for a in args]
        if name == "abs" and len(items) == 1:
            return abs(items[0])
        if name == "sum" and items:
            total = Decimal(0)
            for item in items:
                total = _CONTEXT.add(total, item)
            return total
        if name in ("min", "max") and items:
            return min(items) if name == "min" else max(items)
        raise ValueError("niedozwolona funkcja")

    tree = ast.parse(expr.strip(), mode="eval")
    return walk(tree.body), constants


def _rounded(value: Decimal, digits: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP, context=_CONTEXT)


class Checker:
    """Wyroki na twierdzenia jednego wyniku. ``inputs`` to teksty danych wejściowych (źródło ``input``)."""

    def __init__(
        self,
        claims: Sequence[Claim],
        tools: Sequence[ToolOutput],
        inputs: Sequence[str] = (),
        evidence: Evidence | None = None,
    ) -> None:
        self._claims = claims
        self._by_id = {c.id: c for c in claims}
        self._tools = {t.ref: t for t in tools} | {t.use_id: t for t in tools if t.use_id}
        self._inputs = Evidence()
        for text in inputs:
            self._inputs.add_text(INPUT, text)
        #: wszystkie źródła przebiegu, do sprawdzania stałych w wyrażeniach
        self._all = evidence
        self._done: dict[str, Verdict] = {}
        self._open: set[str] = set()

    def run(self) -> list[Verdict]:
        return [self._check(c) for c in self._claims]

    def _check(self, claim: Claim) -> Verdict:
        if claim.id in self._done:
            return self._done[claim.id]
        self._open.add(claim.id)
        if claim.problem:
            verdict = Verdict(claim, "invalid", claim.problem)
        elif claim.kind == "opinion":
            verdict = Verdict(claim, "opinion")
        elif claim.kind in ("absence", "effect"):
            verdict = Verdict(claim, "unchecked", "not_supported_yet")
        elif claim.value is None:
            verdict = Verdict(claim, "invalid", "no_value")
        else:
            verdict = self._quote(claim) if claim.kind == "quote" else self._calculation(claim)
            if verdict.outcome == "confirmed" and self._text_differs(claim):
                verdict = Verdict(claim, "refuted", "text_differs")
        self._open.discard(claim.id)
        self._done[claim.id] = verdict
        return verdict

    @staticmethod
    def _text_differs(claim: Claim) -> bool:
        """Człowiek czyta ``text``, a kod sprawdza ``value``: gdy podają różne dane, dowód niczego nie dowodzi."""
        ev = Evidence()
        ev.add_value("value", claim.value)
        kinds = {a.kind for a in extract(str(claim.value))}
        told = [a for a in extract(claim.text) if a.kind in kinds]
        return bool(told) and not any(ev.find(a) for a in told)

    def _quote(self, claim: Claim) -> Verdict:
        if not claim.sources:
            return Verdict(claim, "invalid", "no_source")
        parts = [self._quote_one(claim, ref) for ref in claim.sources]
        for outcome in ("invalid", "refuted", "unknown"):  # każde wskazane źródło musi potwierdzać
            for part in parts:
                if part.outcome == outcome:
                    return part
        weakest = next((p for p in parts if p.rank == "text"), parts[0])
        return Verdict(claim, "confirmed", rank=weakest.rank, mock=any(p.mock for p in parts))

    def _quote_one(self, claim: Claim, ref: str) -> Verdict:
        m = _REF.fullmatch(ref)
        if m is None:
            return Verdict(claim, "invalid", "bad_from")
        name, path = m[1], m[2] or ""
        if name == INPUT:
            if self._occurs(claim.value, self._inputs):
                return Verdict(claim, "confirmed", rank="text")
            return Verdict(claim, "refuted", "not_in_source")
        tool = self._tools.get(name)
        if tool is None:
            return Verdict(claim, "refuted", "no_such_call")
        if tool.name in ECHO_TOOLS:
            return Verdict(claim, "refuted", "own_text")
        if tool.text is None:
            return Verdict(claim, "unknown", "source_missing")
        if path and tool.data is not None:
            found = _at_path(tool.data, path)
            if found is _MISSING:
                return Verdict(claim, "refuted", "no_path")
            if _same(claim.value, found):
                return Verdict(claim, "confirmed", rank="field", mock=tool.mock)
            return Verdict(claim, "refuted", "value_differs")
        if path and tool.cut and tool.body.lstrip().startswith(("{", "[")):
            return Verdict(claim, "unknown", "source_cut")
        ev = Evidence()
        ev.add_tool(tool)
        if self._occurs(claim.value, ev):
            return Verdict(claim, "confirmed", rank="text", mock=tool.mock)
        if ev.incomplete:
            return Verdict(claim, "unknown", "source_cut")
        return Verdict(claim, "refuted", "not_in_source")

    @staticmethod
    def _occurs(value: Any, ev: Evidence) -> bool:
        if isinstance(value, bool):
            return False  # „true” w dowolnym tekście niczego nie dowodzi, trzeba wskazać pole
        if ev.has_number(_numbers(value)):
            return True
        if isinstance(value, str):
            if ev.contains_phrase(value):
                return True
            atoms = extract(value)
            if len(atoms) == 1 and atoms[0].kind == "date":
                return ev.find(atoms[0]) is not None
        return False

    def _calculation(self, claim: Claim) -> Verdict:
        claimed = _numbers(claim.value)
        if not claimed or not claim.expr.strip():
            return Verdict(claim, "invalid", "no_value" if not claimed else "no_expr")
        used: list[Verdict] = []

        def operand(name: str) -> Decimal:
            source = self._by_id.get(name)
            if source is None or name in self._open:
                raise ValueError("nieznane albo zapętlone twierdzenie")
            used.append(self._check(source))
            numbers = _numbers(source.value)
            if len(numbers) != 1:
                raise ValueError("twierdzenie bez jednej liczby")
            return next(iter(numbers))

        try:
            result, constants = _calc(claim.expr, operand)
        except (ValueError, SyntaxError, RecursionError, MemoryError):
            return Verdict(claim, "invalid", "bad_expr")
        except ArithmeticError:
            return Verdict(claim, "invalid", "not_computable")
        exact = result in claimed
        if not exact and not any(self._rounds_to(result, c) for c in claimed):
            return Verdict(claim, "refuted", "result_differs")
        for outcome in ("refuted", "invalid", "unknown", "unchecked", "opinion"):
            if any(v.outcome == outcome for v in used):
                bad: Outcome = "refuted" if outcome == "refuted" else "unknown"
                return Verdict(claim, bad, "operand_not_confirmed")
        for number in constants - _FREE_CONSTANTS:
            if self._all is None or not self._all.has_number([number]):
                return Verdict(claim, "unknown", "constant_without_source")
        return Verdict(
            claim, "confirmed", rank="calc", approx=not exact, mock=any(v.mock for v in used)
        )

    @staticmethod
    def _rounds_to(result: Decimal, claimed: Decimal) -> bool:
        exponent = claimed.as_tuple().exponent
        digits = max(0, -exponent) if isinstance(exponent, int) else 0
        try:
            return _rounded(result, digits) == claimed
        except ArithmeticError:
            return False


def check_claims(
    claims: Sequence[Claim],
    tools: Sequence[ToolOutput],
    inputs: Sequence[str] = (),
    evidence: Evidence | None = None,
) -> list[Verdict]:
    return Checker(claims, tools, inputs, evidence).run()
