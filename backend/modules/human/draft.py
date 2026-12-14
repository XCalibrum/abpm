# SPDX-License-Identifier: LicenseRef-ABPM
"""Szkic odpowiedzi na zadanie manualne: wartości wpisane przez człowieka, zanim zadanie zostanie wysłane,
i propozycje zmian asystenta. Asystent sam niczego nie zmienia: składa propozycję (``propose``), a do szkicu
trafia ona dopiero po zgodzie człowieka (``decide``). Propozycja jest niezmienna, więc człowiek zgadza się
dokładnie na to, co widział. Kształt jak w formularzu przeglądarki::

    {"values": {pole: wartość}, "records": {pole_obiekt: {rekord: {pole: wartość}}},
     "rev": 3, "agent": {"values": {pole: rev}, "records": {pole_obiekt: {rekord: {pole: rev}}}}}

``agent`` mówi, które wartości i w której wersji pochodzą od asystenta: przeglądarka przyjmuje tylko nowsze od
tych, które już widziała, więc nie nadpisuje tego, co człowiek właśnie wpisuje.
"""

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, NotFound
from modules.human.models import HumanTask

MAX_DRAFT_CHARS = 200_000
MAX_PROPOSALS = 30
MAX_TEXT_SHOWN = 2000
#: jeden zapis naraz: człowiek i asystent piszą do tego samego szkicu
lock = asyncio.Lock()


def _require_open_manual(task: HumanTask) -> None:
    if task.status != "open":
        raise Conflict("human.closed", "To zadanie zostało już zamknięte.")
    if task.kind != "manual":
        raise DomainError("human.no_draft", "Szkic ma tylko zadanie manualne.", status_code=422)


def _store(task: HumanTask, draft: dict[str, Any]) -> None:
    if len(json.dumps(draft, ensure_ascii=False, default=str)) > MAX_DRAFT_CHARS:
        raise DomainError("human.draft_too_large", "Szkic zadania jest zbyt duży.", status_code=422)
    task.draft = draft


def apply(
    task: HumanTask,
    values: dict[str, Any],
    records: dict[str, dict[str, dict[str, Any]]],
    *,
    by_agent: bool,
) -> None:
    """Dokłada zmiany do szkicu (bez commita). Nieznane pola i rekordy odpadają."""
    _require_open_manual(task)
    draft = copy.deepcopy(task.draft or {})
    rev = int(draft.get("rev") or 0) + 1
    agent = draft.setdefault("agent", {})
    keys = {
        f.get("key") for s in (task.form or {}).get("sections", []) for f in s.get("fields", [])
    }
    for key, value in values.items():
        if key not in keys:
            continue
        draft.setdefault("values", {})[key] = value
        if by_agent:
            agent.setdefault("values", {})[key] = rev
    for element, rows in records.items():
        payload = (task.prefill or {}).get(element)
        if element not in keys or not isinstance(payload, dict):
            continue
        known = {r.get("id") for r in payload.get("records") or []}
        fields = {f.get("key") for f in payload.get("fields") or []}
        for record_id, data in rows.items():
            if record_id not in known:
                continue
            for key, value in data.items():
                if key not in fields:
                    continue
                draft.setdefault("records", {}).setdefault(element, {}).setdefault(record_id, {})[
                    key
                ] = value
                if by_agent:
                    agent.setdefault("records", {}).setdefault(element, {}).setdefault(
                        record_id, {}
                    )[key] = rev
    draft["rev"] = rev
    _store(task, draft)


def _form_fields(task: HumanTask) -> list[dict[str, Any]]:
    return [f for s in (task.form or {}).get("sections", []) for f in s.get("fields", [])]


def current_value(task: HumanTask, key: str) -> Any:
    """Wartość pola jak w przeglądarce: szkic, a bez niego dane zadania."""
    drafted = (task.draft or {}).get("values", {})
    return drafted[key] if key in drafted else (task.prefill or {}).get(key)


def _text(field: dict[str, Any], value: Any) -> str:
    """Wartość do pokazania człowiekowi przed zgodą (pusta = pusty tekst, przeglądarka to nazywa)."""
    labels = {o.get("key"): o.get("label") for o in field.get("options") or []}
    if isinstance(value, dict) and "selected" in value:  # tabela: zaznaczone wiersze
        rows = value.get("rows") or []
        picked = [rows[i] for i in value["selected"] if 0 <= i < len(rows)]
        value = [", ".join(str(v) for v in row.values()) for row in picked]
    elif field.get("type") == "table":  # przed pierwszą zmianą w tabeli nic nie jest zaznaczone
        value = None
    if value is None or value == "" or value == []:
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, list):
        return "; ".join(str(labels.get(v, v)) for v in value)[:MAX_TEXT_SHOWN]
    return str(labels.get(value, value))[:MAX_TEXT_SHOWN]


def describe(task: HumanTask, proposal: dict[str, Any]) -> list[dict[str, str]]:
    """``[{field, before, after}]``: co dokładnie zmieni zgoda, względem obecnych wartości formularza."""
    fields = {f.get("key"): f for f in _form_fields(task)}
    out = [
        {
            "field": fields[key].get("label") or key,
            "before": _text(fields[key], current_value(task, key)),
            "after": _text(fields[key], value),
        }
        for key, value in (proposal.get("values") or {}).items()
        if key in fields
    ]
    drafted = (task.draft or {}).get("records", {})
    for element, rows in (proposal.get("records") or {}).items():
        payload = (task.prefill or {}).get(element) or {}
        columns = {f.get("key"): f for f in payload.get("fields") or []}
        first = next((k for k, f in columns.items() if f.get("type") != "file"), "")
        for record_id, data in rows.items():
            found = next(
                (r for r in payload.get("records") or [] if r.get("id") == record_id), None
            )
            if found is None:
                continue
            now = {**found.get("data", {}), **drafted.get(element, {}).get(record_id, {})}
            name = _text(columns.get(first, {}), now.get(first)) or record_id[:8]
            out += [
                {
                    "field": f"{name}: {columns[key].get('label') or key}",
                    "before": _text(columns[key], now.get(key)),
                    "after": _text(columns[key], value),
                }
                for key, value in data.items()
                if key in columns
            ]
    return out


def proposals(task: HumanTask) -> list[dict[str, Any]]:
    """Propozycje do pokazania (najstarsza pierwsza). Przy rozstrzygniętych zostaje to, co widział człowiek."""
    return [
        {
            "id": p["id"],
            "status": p["status"],
            "created_at": p["created_at"],
            "changes": p.get("changes") or describe(task, p),
        }
        for p in (task.draft or {}).get("proposals", [])
    ]


def _targets(proposal: dict[str, Any]) -> set[tuple[str, ...]]:
    out: set[tuple[str, ...]] = {(k,) for k in proposal.get("values") or {}}
    for element, rows in (proposal.get("records") or {}).items():
        out |= {(element, rid, k) for rid, data in rows.items() for k in data}
    return out


def add_proposal(
    task: HumanTask,
    values: dict[str, Any],
    records: dict[str, dict[str, dict[str, Any]]],
) -> list[dict[str, str]]:
    """Nowa propozycja asystenta (bez commita). Starsza czekająca, w całości przykryta nową, traci ważność."""
    _require_open_manual(task)
    draft = copy.deepcopy(task.draft or {})
    new = {
        "id": uuid4().hex,
        "status": "pending",
        "created_at": utcnow().isoformat(),
        "values": values,
        "records": records,
    }
    kept = draft.get("proposals", [])
    for old in kept:
        if old["status"] == "pending" and _targets(old) <= _targets(new):
            old["changes"], old["status"] = describe(task, old), "replaced"
    draft["proposals"] = [*kept, new][-MAX_PROPOSALS:]
    _store(task, draft)
    return describe(task, new)


def apply_decision(task: HumanTask, proposal_id: str, accept: bool) -> None:
    """Zgoda wpisuje dokładnie tę propozycję do szkicu, odmowa tylko ją zamyka (bez commita)."""
    _require_open_manual(task)
    found = next(
        (p for p in (task.draft or {}).get("proposals", []) if p["id"] == proposal_id), None
    )
    if found is None:
        raise NotFound("propozycja", proposal_id)
    if found["status"] != "pending":
        raise Conflict("human.proposal_decided", "Ta propozycja nie czeka już na decyzję.")
    shown = describe(task, found)
    if accept:
        apply(task, found.get("values") or {}, found.get("records") or {}, by_agent=True)
    draft = copy.deepcopy(task.draft or {})
    for p in draft["proposals"]:
        if p["id"] == proposal_id:
            p["status"], p["changes"] = "accepted" if accept else "rejected", shown
    _store(task, draft)


async def save(
    s: AsyncSession,
    task: HumanTask,
    values: dict[str, Any],
    records: dict[str, dict[str, dict[str, Any]]],
) -> None:
    """Zapis człowieka. Pod blokadą i z commitem (inaczej drugi piszący czytałby stary szkic)."""
    async with lock:
        await s.refresh(task)
        apply(task, values, records, by_agent=False)
        await s.commit()


async def propose(
    s: AsyncSession,
    task: HumanTask,
    values: dict[str, Any],
    records: dict[str, dict[str, dict[str, Any]]],
) -> list[dict[str, str]]:
    async with lock:
        await s.refresh(task)
        changes = add_proposal(task, values, records)
        await s.commit()
    return changes


async def decide(s: AsyncSession, task: HumanTask, proposal_id: str, accept: bool) -> None:
    async with lock:
        await s.refresh(task)
        apply_decision(task, proposal_id, accept)
        await s.commit()
