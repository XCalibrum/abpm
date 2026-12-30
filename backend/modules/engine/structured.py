# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane strukturalne kroków: blok ``abpm-data`` z odpowiedzi agenta i surowe odpowiedzi jego narzędzi.

Dzięki temu wynik formularza (np. status weryfikacji, limit kredytowy, numery referencyjne) nie zależy od tego, co agent
przepisał do tekstu: pola czytają dane po ścieżce (``Credit_Req_Header_F5503201.0.NameAlpha``). Stan trzymamy
w ``ProcessRun.state``: ``data[krok]`` (obiekt z bloku agenta) i ``tools[krok]`` (lista wywołań narzędzi).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.redaction import redact
from modules import mcp_gateway
from modules.engine import protocol
from modules.engine.models import ExcerptText
from modules.runtime import AgentRun, RunEvent

#: twardy limit jednej wartości w przebiegu (wynik kroku, odpowiedź usługi, pole formularza), powyżej czytelny błąd
MAX_VALUE_CHARS = 1_000_000
#: twardy limit całego stanu przebiegu (``ProcessRun.state``)
MAX_STATE_CHARS = 10_000_000
#: ile danych przebiegu dostaje jednorazowe pytanie do AI (bez narzędzi, więc bez doczytywania)
AI_CONTEXT_CHARS = 200_000
MAX_DATA_CHARS = MAX_VALUE_CHARS
#: ile wywołań narzędzi trzymamy. Ostatnie wywołanie każdej operacji zostaje zawsze (to je czyta mapowanie)
MAX_TOOL_CALLS = 30
#: łączny rozmiar odpowiedzi narzędzi jednego kroku, powyżej starsze powtórzenia tracą treść
MAX_TOOLS_TOTAL = 2_000_000
#: klucz znacznika odpowiedzi ponad limit: wartość to jej rozmiar
TOO_BIG = "__za_duze__"
#: tyle znaków napisu zostaje w zapisanym zdarzeniu przebiegu (``runtime.manager.EVENT_TEXT_MAX``)
EVENT_STRING = 8000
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
    """Tekst bez bloków ``abpm-data`` (dane żyją osobno, tekst zostaje czytelny). Blok ponad limit zostaje w tekście,
    bo nie trafił do danych."""
    return _DATA.sub(
        lambda m: m.group(0) if len(m.group(1)) > MAX_DATA_CHARS else "", text or ""
    ).strip()


def size_of(value: Any) -> int:
    if isinstance(value, str):
        return len(value)
    return len(json.dumps(value, ensure_ascii=False, default=str))


def too_big(what: str, size: int, limit: int | None = None) -> DomainError:
    limit = MAX_VALUE_CHARS if limit is None else limit
    return DomainError(
        "engine.too_big",
        f"{what}: {size} znaków, a limit to {limit}. Zawęź dane (filtry, strony) albo podziel je na części.",
    )


def fair_clip(sections: list[tuple[str, str]], budget: int) -> str:
    """Sekcje ``(tytuł, tekst)`` w budżecie: krótkie w całości, długie równo skrócone, z oznaczeniem."""
    share = budget
    left = len(sections)
    for size in sorted(len(text) for _title, text in sections):
        if size * left > share:
            break
        share -= size
        left -= 1
    cap = share // left if left else budget
    return "\n\n".join(
        f"## {title}\n{text}"
        if len(text) <= cap
        else f"## {title}\n{text[:cap]}\n…(skrócone: pokazano {cap} z {len(text)} znaków)"
        for title, text in sections
    )


def _operation(tool_name: str) -> str:
    return tool_name.rsplit(_SEP, 1)[-1]


def _parse_result(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def response_key(agent_run_id: str, name: str, args: Any) -> str:
    """Klucz pełnej odpowiedzi narzędzia: ten sam z bramki (nazwa bez przedrostka) i ze zdarzenia agenta."""
    if name.startswith("mcp__"):
        name = name.split(_SEP, 2)[-1]
    body = json.dumps(
        [agent_run_id, name, redact(_short(args))],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(body.encode()).hexdigest()


def _short(value: Any) -> Any:
    """Długie napisy argumentów zdarzenie przebiegu zapisuje ucięte (runtime), więc klucz liczy się z początku."""
    if isinstance(value, str):
        return value[:EVENT_STRING]
    if isinstance(value, dict):
        return {k: _short(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_short(v) for v in value]
    return value


def keeper(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> Callable[[mcp_gateway.Grant, str, dict[str, Any], str], Awaitable[None]]:
    """Bramka narzędzi oddaje agentowi najwyżej 100 tys. znaków (a CLI bywa jeszcze ciaśniejsze). Dla przebiegu
    procesu trzymamy całą odpowiedź, żeby mapowanie ``tool:`` i ``data`` widziały wszystko."""

    async def keep(grant: mcp_gateway.Grant, name: str, args: dict[str, Any], text: str) -> None:
        if not grant.run_id:
            return
        async with sessionmaker() as s:
            run = await s.get(AgentRun, grant.run_id)
            if run is None or run.kind != "process" or not run.context_ref:
                return
            if len(text) > MAX_VALUE_CHARS:
                found = _parse_result(text)
                text = json.dumps({"status": found.get("status"), "data": {TOO_BIG: len(text)}})
            digest = response_key(run.id, name, args)
            row = await s.get(ExcerptText, (run.context_ref, digest))
            if row is None:
                s.add(ExcerptText(run_id=run.context_ref, digest=digest, text=text))
            else:
                row.text = text
            await s.commit()

    return keep


async def collect_tools(s: AsyncSession, agent_run_id: str) -> list[dict[str, Any]]:
    """Wywołania narzędzi usług w jednym uruchomieniu agenta: operacja, żądanie, status, odpowiedź, znacznik MOCK."""
    run = await s.get(AgentRun, agent_run_id)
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
        name = str(use.get("name", ""))
        raw_input = use.get("input")
        request: dict[str, Any] = raw_input if isinstance(raw_input, dict) else {}
        text = str(ev.data.get("text", ""))
        error = bool(ev.data.get("is_error"))
        kept = (
            await s.get(ExcerptText, (run.context_ref, response_key(run.id, name, request)))
            if run is not None and run.context_ref
            else None
        )
        if kept is not None:  # pełna odpowiedź z bramki, także gdy agent dostał jej kawałek
            text, error = kept.text, False
        parsed = _parse_result(text)
        # usługi oddają ``{status, data}``, narzędzia dodatków i inne serwery MCP sam obiekt wyniku
        body = parsed.get("error") if error else parsed.get("data", parsed)
        if not parsed:
            body = text
        if (size := size_of(body)) > MAX_VALUE_CHARS:
            body = {TOO_BIG: size}
        calls.append(
            {
                "operation": _operation(name),
                "tool": name,
                "request": request.get("body", request),
                "status": parsed.get("status"),
                # skutek odłożony do poczekalni jeszcze nie zaszedł
                "ok": not error and not parsed.get("held"),
                "mock": bool(parsed.get("mock")),
                "mock_example": parsed.get("mock_example"),
                "response": body,
            }
        )
    return _bounded(calls)


def _bounded(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ostatnie wywołanie każdej operacji zostaje zawsze, starsze powtórzenia tylko do limitu liczby i rozmiaru."""
    last = {c["operation"]: i for i, c in enumerate(calls)}
    needed = set(last.values())
    spare = max(0, MAX_TOOL_CALLS - len(needed))
    older = [i for i in range(len(calls)) if i not in needed]
    keep = needed | set(older[len(older) - spare :] if spare else [])
    total = sum(size_of(calls[i]["response"]) for i in needed)
    for i in sorted(keep - needed, reverse=True):
        total += size_of(calls[i]["response"])
        if total > MAX_TOOLS_TOTAL:
            calls[i]["response"] = {"skrócone": True}
    return [c for i, c in enumerate(calls) if i in keep]


def step_data(st: dict[str, Any], step_id: str) -> Any:
    """Dane kroku. Duża odpowiedź usługi jest zapisana raz (w wywołaniu), nie drugi raz w ``data``."""
    data = (st.get("data") or {}).get(step_id)
    if data is None:
        calls = (st.get("tools") or {}).get(step_id) or []
        data = next((c.get("response") for c in calls if c.get("as_data")), None)
    return data


def data_value(st: dict[str, Any], step_id: str, path: str) -> Any:
    """Wartość z bloku ``abpm-data`` kroku po ścieżce (pusta ścieżka = cały obiekt)."""
    return dig(step_data(st, step_id) or {}, path)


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
    response = pick.get("response")
    if isinstance(response, dict) and TOO_BIG in response:
        raise too_big(f"Odpowiedź narzędzia „{pick.get('operation')}”", response[TOO_BIG])
    return dig(response, path)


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
        "data": step_data(st, step_id),
        "tools": [
            {k: c.get(k) for k in ("operation", "status", "mock", "response")}
            for c in (st.get("tools") or {}).get(step_id, [])
        ],
    }
