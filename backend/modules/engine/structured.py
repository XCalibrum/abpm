# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane strukturalne kroków: blok ``abpm-data`` z odpowiedzi agenta i surowe odpowiedzi jego narzędzi.

Dzięki temu wynik formularza (np. status weryfikacji, limit kredytowy, numery referencyjne) nie zależy od tego, co agent
przepisał do tekstu: pola czytają dane po ścieżce (``Credit_Req_Header_F5503201.0.NameAlpha``). Stan trzymamy
w ``ProcessRun.state``: ``data[krok]`` (obiekt z bloku agenta) i ``tools[krok]`` (lista wywołań narzędzi).
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.engine import protocol
from modules.runtime import RunEvent

MAX_DATA_CHARS = 200_000
#: ile znaków danych zdarzenia trafia do treści zadania podprocesu
EVENT_TEXT = 30_000
MAX_TOOL_CALLS = 30
MAX_RESPONSE_CHARS = 150_000
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
_DATA = re.compile(r"```abpm-data[ \t]*\r?\n(.*?)```", re.DOTALL)
_SEP = "__"


def dig(value: Any, path: str) -> Any:
    """Wartość zagnieżdżona po ścieżce ``a.b.0.c`` (słowniki po kluczu, listy po numerze). Brak = ``None``."""
    cur = value
    for part in path.split(".") if path else []:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def parse_data(text: str) -> dict[str, Any] | None:
    """Obiekt z (pierwszego poprawnego) bloku ``abpm-data`` odpowiedzi agenta. Brak albo błąd = ``None``."""
    for m in _DATA.finditer(text or ""):
        if len(m.group(1)) > MAX_DATA_CHARS:
            continue
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def strip_data(text: str) -> str:
    """Tekst bez bloków ``abpm-data`` (dane żyją osobno, tekst zostaje czytelny)."""
    return _DATA.sub("", text or "").strip()


def _operation(tool_name: str) -> str:
    return tool_name.rsplit(_SEP, 1)[-1]


def _parse_result(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


async def collect_tools(s: AsyncSession, agent_run_id: str) -> list[dict[str, Any]]:
    """Wywołania narzędzi usług w jednym uruchomieniu agenta: operacja, żądanie, status, odpowiedź, znacznik MOCK."""
    events = await s.scalars(
        select(RunEvent)
        .where(RunEvent.run_id == agent_run_id, RunEvent.kind.in_(("tool_use", "tool_result")))
        .order_by(RunEvent.seq)
    )
    uses: dict[str, dict[str, Any]] = {}
    calls: list[dict[str, Any]] = []
    for ev in events:
        if ev.kind == "tool_use":
            # doczytywanie skróconej treści to nie odpowiedź usługi: nie może wypchnąć prawdziwych wywołań
            if ev.data.get("name") != f"mcp__abpm__{protocol.READ_TOOL}":
                uses[str(ev.data.get("id", ""))] = ev.data
            continue
        use = uses.get(str(ev.data.get("tool_use_id", "")))
        if use is None:
            continue
        parsed = _parse_result(str(ev.data.get("text", "")))
        error = bool(ev.data.get("is_error"))
        body = parsed.get("error") if error else parsed.get("data")
        if len(json.dumps(body, ensure_ascii=False, default=str)) > MAX_RESPONSE_CHARS:
            body = {"skrócone": True}
        raw_input = use.get("input")
        request: dict[str, Any] = raw_input if isinstance(raw_input, dict) else {}
        calls.append(
            {
                "operation": _operation(str(use.get("name", ""))),
                "tool": str(use.get("name", "")),
                "request": request.get("body", request),
                "status": parsed.get("status"),
                # skutek odłożony do poczekalni jeszcze nie zaszedł
                "ok": not error and not parsed.get("held"),
                "mock": bool(parsed.get("mock")),
                "mock_example": parsed.get("mock_example"),
                "response": body if parsed else str(ev.data.get("text", ""))[:2000],
            }
        )
    return calls[-MAX_TOOL_CALLS:]


def data_value(st: dict[str, Any], step_id: str, path: str) -> Any:
    """Wartość z bloku ``abpm-data`` kroku po ścieżce (pusta ścieżka = cały obiekt)."""
    return dig((st.get("data") or {}).get(step_id) or {}, path)


def tool_value(st: dict[str, Any], step_id: str, operation: str, path: str) -> Any:
    """Wartość z odpowiedzi narzędzia kroku: ostatnie wywołanie danej operacji (puste = ostatnie w ogóle).
    Ścieżka ``@status``, ``@mock`` i ``@ok`` czyta metadane wywołania, inna ścieżka odpowiedź."""
    calls = (st.get("tools") or {}).get(step_id) or []
    pick = next(
        (c for c in reversed(calls) if not operation or c.get("operation") == operation), None
    )
    if pick is None:
        return None
    if path.startswith("@"):
        return pick.get(path[1:])
    return dig(pick.get("response"), path)


def _number(text: str) -> float | None:
    try:
        number = float(text.replace("\u00a0", "").replace(" ", "").replace(",", "."))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def rule_matches(value: Any, op: str, expected: str) -> bool:
    """Warunek bramki z danych. Brak wartości nie spełnia żadnego warunku, także „różne od”: brak danych
    ma prowadzić drogą „w pozostałych przypadkach”, nie przypadkową gałęzią."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return False
    if isinstance(value, list):
        if op not in ("eq", "ne", "contains"):
            return False
        hit = any(
            rule_matches(v, "contains" if op == "contains" else "eq", expected) for v in value
        )
        return not hit if op == "ne" else hit
    want = expected.strip().casefold()
    if isinstance(value, bool):
        text = "tak" if value else "nie"
        want = {"true": "tak", "false": "nie"}.get(want, want)
    else:
        text = str(value).strip().casefold()
    if op == "contains":
        return want in text
    left, right = _number(text), _number(want)
    both = left is not None and right is not None
    if op in ("eq", "ne"):
        # tekst z cyframi (numer, kod) porównujemy dosłownie, liczbę po wartości
        same = left == right if both and isinstance(value, int | float) else text == want
        return same if op == "eq" else not same
    a: Any
    b: Any
    if left is not None and right is not None:
        a, b = left, right
    elif _ISO_DATE.match(text) and _ISO_DATE.match(want):
        a, b = text, want
    else:
        return False
    return bool({"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}.get(op, False))


def step_data_shape(st: dict[str, Any], step_id: str) -> dict[str, Any]:
    """Ostatnie dane kroku do podglądu w edytorze (drzewo pól): blok agenta i odpowiedzi narzędzi."""
    return {
        "data": (st.get("data") or {}).get(step_id),
        "tools": [
            {k: c.get(k) for k in ("operation", "status", "mock", "response")}
            for c in (st.get("tools") or {}).get(step_id, [])
        ],
    }
