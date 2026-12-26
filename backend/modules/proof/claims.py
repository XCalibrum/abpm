# SPDX-License-Identifier: LicenseRef-ABPM
"""Blok ``abpm-proof``: parser odporny na błędne dane i sprawdzacz twierdzeń. Zwykły kod, bez AI."""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Context, Decimal, DivisionByZero, InvalidOperation, Overflow
from typing import Any, Literal

from modules.proof.atoms import Reading, extract
from modules.proof.evidence import Evidence, ToolOutput, load_json, usable

Outcome = Literal["confirmed", "refuted", "unknown", "unchecked", "opinion", "invalid"]
KINDS = ("quote", "calc", "absence", "effect", "opinion")
#: źródło „dane wejściowe” w polu ``from``
INPUT = "input"
MAX_BLOCK_CHARS = 200_000
MAX_CLAIMS = 200
MAX_TEXT = 2000
MAX_EXPR = 500
MAX_SOURCES = 50
#: najwięcej wartości z jednej ścieżki z ``[*]``
MAX_VALUES = 10_000
_OPEN = re.compile(r"```abpm-proof[ \t]*\r?\n")
_BLOCK = re.compile(r"```abpm-proof[ \t]*\r?\n.*?(?:```|\Z)", re.DOTALL)
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,39}")
#: ``s1`` w wyrażeniu to pierwsze źródło z ``from``
_SOURCE_NAME = re.compile(r"s([1-9]\d?)")
_REF = re.compile(r"\s*([^\s:]+)\s*(?::\s*(.*?)\s*)?", re.DOTALL)
#: stałe w wyrażeniu, które nie wnoszą nowej informacji. Każda inna (np. stawka) wymaga źródła
#: (procent, połowa, przeliczenia jednostek i czasu)
_FREE_CONSTANTS = frozenset(Decimal(n) for n in (0, 1, 2, 7, 12, 24, 60, 100, 1000))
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


def strip_proof(text: str) -> str:
    """Tekst bez bloków ``abpm-proof``, także niedomkniętego na końcu."""
    return _BLOCK.sub("", text or "").strip()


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


def _targets(value: Any) -> list[Reading]:
    """Odczyty wartości policzonej ze znakiem i dokładnością zapisu (``9,3%`` to 9,3 albo 0,093)."""
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, int | Decimal):
        number = Decimal(value)
        exponent = number.as_tuple().exponent
        if not usable(number) or not isinstance(exponent, int):
            return []
        return [Reading(number, Decimal(1).scaleb(min(0, exponent)))]
    if not _numbers(value):
        return []
    atom = extract(value)[0]
    sign = -1 if value[: atom.start].rstrip().endswith(("-", "−")) else 1
    return [Reading(sign * r.value, r.quantum) for r in atom.readings]


def _day_matches(result: Decimal, days: set[str]) -> bool:
    if result != result.to_integral_value() or not 1 <= result <= date.max.toordinal():
        return False
    found = date.fromordinal(int(result)).isoformat()
    return found in days or found[5:] in days


_MISSING = object()


class _Unresolved(Exception):
    """Wskazanego źródła nie da się użyć w działaniu."""

    def __init__(self, verdict: Verdict) -> None:
        super().__init__(verdict.reason)
        self.verdict = verdict


def _resolve(data: Any, path: str) -> Any:
    """Wartość pod ścieżką ``items[0].total`` albo ``items.0.total``. ``[*]`` zbiera wartość ze wszystkich pozycji listy
    (pozycje bez niej są pomijane). Brak to ``_MISSING``, bo ``null`` też jest wartością."""
    cur = data
    parts = re.sub(r"\[(\d+|\*)\]", r".\1", path).strip(".").split(".")
    for at, part in enumerate(parts):
        if part == "*":
            if not isinstance(cur, list):
                return _MISSING
            rest = ".".join(parts[at + 1 :])
            if not rest:
                return cur[:MAX_VALUES]
            out: list[Any] = []
            for item in cur[:MAX_VALUES]:
                found = _resolve(item, rest)
                if found is _MISSING or found is None:
                    continue
                out += found if isinstance(found, list) and "*" in parts[at + 1 :] else [found]
            return out[:MAX_VALUES] if out else _MISSING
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


class _Calc:
    """Wynik wyrażenia i użyte stałe. Dozwolone tylko: ``+ - * /``, nawiasy, liczby, nazwy (źródła ``s1`` i twierdzenia),
    ``round``, ``sum``, ``avg``, ``count``, ``min``, ``max``, ``abs``. Drzewo jest chodzone ręcznie, nic nie jest
    wykonywane. ``names`` oddaje liczbę albo listę wartości spod ``[*]``, daty są numerami dni."""

    def __init__(self, names: Callable[[str], Any], number: Callable[[Any], Decimal]) -> None:
        self._names = names
        self._number = number
        self.constants: set[Decimal] = set()
        #: daty wpisane w wyrażeniu w cudzysłowie
        self.dates: set[str] = set()

    def run(self, expr: str) -> Decimal:
        return self._one(ast.parse(expr.strip(), mode="eval").body)

    def _one(self, node: ast.expr) -> Decimal:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if not _days(node.value):
                raise ValueError("napis, który nie jest datą")
            self.dates.add(node.value)
            return self._number(node.value)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, int | float):
                raise ValueError("stała")
            number = Decimal(repr(node.value))
            if not usable(number):
                raise ValueError("stała")
            self.constants.add(number)
            return number
        if isinstance(node, ast.Name):
            found = self._names(node.id)
            if isinstance(found, list):
                if len(found) != 1:
                    raise ValueError("lista zamiast jednej wartości")
                found = found[0]
            return self._number(found)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            inner = self._one(node.operand)
            return -inner if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp):
            left, right = self._one(node.left), self._one(node.right)
            if isinstance(node.op, ast.Add):
                return _CONTEXT.add(left, right)
            if isinstance(node.op, ast.Sub):
                return _CONTEXT.subtract(left, right)
            if isinstance(node.op, ast.Mult):
                return _CONTEXT.multiply(left, right)
            if isinstance(node.op, ast.Div):
                return _CONTEXT.divide(left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            return self._call(node.func.id, node.args)
        raise ValueError("niedozwolone wyrażenie")

    def _many(self, args: list[ast.expr]) -> list[Any]:
        """Argumenty funkcji zbiorczej, listy ze źródeł są rozwijane."""
        if len(args) == 1 and isinstance(args[0], ast.List | ast.Tuple):
            args = args[0].elts
        out: list[Any] = []
        for arg in args:
            found = self._names(arg.id) if isinstance(arg, ast.Name) else self._one(arg)
            out += found if isinstance(found, list) else [found]
        if not out or len(out) > MAX_VALUES:
            raise ValueError("pusta albo zbyt długa lista")
        return out

    def _call(self, name: str, args: list[ast.expr]) -> Decimal:
        if name == "round" and len(args) in (1, 2):
            digits = 0
            if len(args) == 2:
                raw = args[1]
                if not isinstance(raw, ast.Constant) or type(raw.value) is not int:
                    raise ValueError("round")
                digits = raw.value
            if not 0 <= digits <= 10:
                raise ValueError("round")
            return _rounded(self._one(args[0]), digits)
        if name == "abs" and len(args) == 1:
            return abs(self._one(args[0]))
        if name not in ("sum", "avg", "count", "min", "max"):
            raise ValueError("niedozwolona funkcja")
        found = self._many(args)
        if name == "count":
            return Decimal(len(found))
        items = [self._number(x) for x in found]
        if name in ("min", "max"):
            return min(items) if name == "min" else max(items)
        total = Decimal(0)
        for item in items:
            total = _CONTEXT.add(total, item)
        return _CONTEXT.divide(total, Decimal(len(items))) if name == "avg" else total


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
        self._tools = {t.ref: t for t in tools if t.ref}
        self._tools |= {t.use_id: t for t in tools if t.use_id}
        self._tool_list = list(tools)
        self._input_texts = list(inputs)
        self._inputs = Evidence()
        for text in inputs:
            self._inputs.add_text(INPUT, text)
        #: wszystkie źródła przebiegu, do sprawdzania stałych w wyrażeniach
        self._all = evidence
        self._done: dict[str, Verdict] = {}
        self._open: set[str] = set()

    def _named(self, name: str) -> list[ToolOutput]:
        """Wywołanie o tym numerze albo wszystkie wywołania narzędzia o tej nazwie (narzędzia bez numeru)."""
        tool = self._tools.get(name.strip("[]"))
        if tool is not None:
            return [tool]
        return [t for t in self._tool_list if name in (t.name, t.short_name)]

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
        parts = [self._quote_tool(claim, tool, path) for tool in self._named(name)]
        for outcome in (
            "confirmed",
            "unknown",
            "refuted",
        ):  # nazwa narzędzia: wystarczy jedno wywołanie
            for part in parts:
                if part.outcome == outcome:
                    return part
        return Verdict(claim, "refuted", "no_such_call")

    def _quote_tool(self, claim: Claim, tool: ToolOutput, path: str) -> Verdict:
        if tool.echo:
            return Verdict(claim, "refuted", "own_text")
        if tool.by_agent:
            return Verdict(claim, "unknown", "other_agent")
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
        targets, days = _targets(claim.value), _days(claim.value)
        if not (targets or days) or not claim.expr.strip():
            return Verdict(claim, "invalid", "no_expr" if targets or days else "no_value")
        best: Verdict | None = None
        # zapis dwuznaczny (``1.240``, chwila z przesunięciem) ma dwa odczyty: wystarczy zgodność z jednym
        for variant in (0, -1):
            verdict, ambiguous = self._evaluate(claim, targets, days, variant)
            if best is None or verdict.outcome == "confirmed":
                best = verdict
            if best.outcome == "confirmed" or not ambiguous:
                break
        assert best is not None
        return best

    def _evaluate(
        self, claim: Claim, targets: list[Reading], days: set[str], variant: int
    ) -> tuple[Verdict, bool]:
        used: list[Verdict] = []
        ambiguous = dated = False

        def number(value: Any) -> Decimal:
            nonlocal ambiguous, dated
            if isinstance(value, Decimal):
                return value
            options = sorted(_numbers(value))
            if not options:
                full = sorted(d for d in _days(value) if len(d) == 10)
                if not full:
                    raise ValueError("wartość nie jest liczbą ani datą")
                options = [Decimal(date.fromisoformat(d).toordinal()) for d in full]
                dated = True
            ambiguous = ambiguous or len(options) > 1
            return options[variant]

        def operand(name: str) -> Any:
            source = self._by_id.get(name)
            if source is not None and source.id != claim.id:
                if name in self._open:
                    raise ValueError("zapętlone twierdzenie")
                used.append(self._check(source))
                return source.value
            at = _SOURCE_NAME.fullmatch(name)
            if at is None or not 1 <= int(at[1]) <= len(claim.sources):
                raise ValueError("nieznana nazwa")
            ref = claim.sources[int(at[1]) - 1]
            if ref in self._by_id and ref != claim.id:
                return operand(ref)
            verdict, value = self._pick(claim, ref)
            used.append(verdict)
            if verdict.outcome != "confirmed":
                raise _Unresolved(verdict)
            return value

        calc = _Calc(operand, number)
        try:
            result = calc.run(claim.expr)
        except _Unresolved as stop:
            return stop.verdict, False
        except (ValueError, SyntaxError, RecursionError, MemoryError):
            return Verdict(claim, "invalid", "bad_expr"), False
        except ArithmeticError:
            return Verdict(claim, "invalid", "not_computable"), False
        if days:
            exact = dated and _day_matches(result, days)
            close = exact
        else:
            exact = any(result == t.value for t in targets)
            close = exact or any(abs(result - t.value) <= t.quantum / 2 for t in targets)
        if not close:
            return Verdict(claim, "refuted", "result_differs"), ambiguous
        for outcome in ("refuted", "invalid", "unknown", "unchecked", "opinion"):
            if any(v.outcome == outcome for v in used):
                bad: Outcome = "refuted" if outcome == "refuted" else "unknown"
                return Verdict(claim, bad, "operand_not_confirmed"), ambiguous
        constants = calc.constants - _FREE_CONSTANTS
        if not used and not constants and not calc.dates:
            return Verdict(claim, "invalid", "no_operand"), ambiguous
        if constants or calc.dates:
            where = self._constant_sources(claim) or Evidence()
            known = all(where.has_number([n]) for n in constants)
            if not known or not all(where.find(extract(d)[0]) for d in calc.dates):
                return Verdict(claim, "unknown", "constant_without_source"), ambiguous
        mock = any(v.mock for v in used)
        return Verdict(claim, "confirmed", rank="calc", approx=not exact, mock=mock), ambiguous

    def _pick(self, claim: Claim, ref: str) -> tuple[Verdict, Any]:
        """Wartość wskazana w ``from`` do użycia w wyrażeniu jako ``s1``."""
        m = _REF.fullmatch(ref)
        if m is None:
            return Verdict(claim, "invalid", "bad_from"), None
        path = m[2] or ""
        tools = self._named(m[1])
        if not tools:
            return Verdict(claim, "refuted", "no_such_call"), None
        if not path:
            return Verdict(claim, "invalid", "no_path"), None
        worst = Verdict(claim, "refuted", "no_path")
        for tool in tools:
            if tool.echo:
                worst = Verdict(claim, "refuted", "own_text")
            elif tool.by_agent:
                worst = Verdict(claim, "unknown", "other_agent")
            elif tool.text is None:
                worst = Verdict(claim, "unknown", "source_missing")
            elif tool.data is None:
                worst = Verdict(claim, "unknown", "source_cut" if tool.cut else "not_structured")
            else:
                found = _at_path(tool.data, path)
                if found is not _MISSING and found is not None:
                    return Verdict(claim, "confirmed", rank="field", mock=tool.mock), found
        return worst, None

    def _constant_sources(self, claim: Claim) -> Evidence | None:
        """Gdzie musi być stała z wyrażenia: we wskazanych źródłach, a bez wskazania gdziekolwiek w przebiegu."""
        names = [m[1] for ref in claim.sources if (m := _REF.fullmatch(ref))]
        tools = [t for n in names if n != INPUT for t in self._named(n) if not t.by_agent]
        if INPUT not in names and not tools:
            return self._all
        ev = Evidence()
        for tool in tools:
            ev.add_tool(tool)
        if INPUT in names:
            for text in self._input_texts:
                ev.add_text(INPUT, text)
        return ev


def check_claims(
    claims: Sequence[Claim],
    tools: Sequence[ToolOutput],
    inputs: Sequence[str] = (),
    evidence: Evidence | None = None,
) -> list[Verdict]:
    return Checker(claims, tools, inputs, evidence).run()
