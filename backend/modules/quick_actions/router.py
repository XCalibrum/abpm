# SPDX-License-Identifier: LicenseRef-ABPM
"""API szybkich akcji: konfiguracja w obiekcie (``object.manage``), menu i uruchomienie z widoku rekordu.
Wyzwalacze rekordów: konfiguracja i ślady uruchomień (``object.manage``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.deps import db_session, get_container
from app.wiring import Container
from modules import objects
from modules.identity import Permission, Principal
from modules.identity.deps import require
from modules.quick_actions import record_triggers, service
from modules.quick_actions.spec import MAX_ACTIONS, QuickActionSpec, RecordTriggerSpec

router = APIRouter(prefix="/objects", tags=["quick_actions"])
manage = require(Permission.OBJECT_MANAGE)


class OrderIn(BaseModel):
    ids: list[str] = Field(max_length=MAX_ACTIONS)


@router.get("/{object_id}/quick-actions")
async def list_actions(
    object_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    rows = await service.list_actions(s, object_id)
    return {"items": [await service.describe(s, p, obj, a) for a in rows]}


@router.get("/{object_id}/quick-actions/process/{process_id}")
async def process_inputs(
    object_id: str,
    process_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Proces do wyboru w akcji: czy opublikowany i jakie ma parametry wejściowe."""
    await objects.access.load(s, p, object_id)
    info = await service.process_info(s, p, process_id)
    if info is None:
        raise NotFound("proces", process_id)
    inputs = [
        {**{k: v for k, v in i.items() if k != "field"}, "options": i["field"].get("options") or []}
        for i in info["inputs"]
    ]
    return {**info, "inputs": inputs}


@router.post("/{object_id}/quick-actions", status_code=201)
async def create_action(
    object_id: str,
    body: QuickActionSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    item = await service.save(s, p, obj, body)
    await s.commit()
    return await service.describe(s, p, obj, item)


@router.put("/{object_id}/quick-actions/order", status_code=204)
async def order_actions(
    object_id: str,
    body: OrderIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await objects.access.load(s, p, object_id)
    await service.reorder(s, p, object_id, body.ids)
    await s.commit()


@router.put("/{object_id}/quick-actions/{action_id}")
async def update_action(
    object_id: str,
    action_id: str,
    body: QuickActionSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    item = await service.save(s, p, obj, body, action_id)
    await s.commit()
    return await service.describe(s, p, obj, item)


@router.delete("/{object_id}/quick-actions/{action_id}", status_code=204)
async def delete_action(
    object_id: str,
    action_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete(s, p, object_id, action_id)
    await s.commit()


async def _record(
    s: AsyncSession, p: Principal, object_id: str, record_id: str
) -> tuple[objects.ObjectDef, dict[str, Any]]:
    obj = await objects.access.load(s, p, object_id)
    rec = await objects.records.get_record(s, objects.live(obj), record_id)
    return obj, dict(rec.data or {})


@router.get("/{object_id}/records/{record_id}/quick-actions")
async def record_actions(
    object_id: str,
    record_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Menu szybkich akcji rekordu: tylko akcje, których reguła widoczności pasuje do rekordu."""
    if not p.can(Permission.PROCESS_RUN):
        return {"items": []}
    obj, data = await _record(s, p, object_id, record_id)
    return {"items": await service.for_record(s, p, obj, data)}


@router.post("/{object_id}/records/{record_id}/quick-actions/{action_id}/run", status_code=201)
async def run_action(
    object_id: str,
    record_id: str,
    action_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Uruchamia proces akcji z danymi wejściowymi z rekordu. Akcja niewidoczna dla rekordu: 409."""
    p.require(Permission.PROCESS_RUN)
    obj, data = await _record(s, p, object_id, record_id)
    item = await service.get_action(s, object_id, action_id)
    spec = service.to_spec(item)
    info = await service.process_info(s, p, item.process_id)
    if (
        info is None
        or service.problems(obj, spec, info)
        or not objects.records.matches(spec.visibility, data)
    ):
        raise DomainError(
            "quick_actions.unavailable",
            f"Akcji „{item.label}” nie można teraz uruchomić dla tego rekordu. Odśwież widok rekordu.",
            status_code=409,
        )
    run = await c.engine.start(
        s,
        p,
        item.process_id,
        values=service.values_for(spec, info, record_id, data),
        source={
            "kind": "manual",
            "label": f"Szybka akcja: {item.label}",
            "origin": (await objects.records.origin(s, [record_id])).to_dict(),
        },
        records=None if service.uses_record(spec) else [(object_id, record_id)],
    )
    return {"run_id": run.id}


@router.get("/{object_id}/record-triggers")
async def list_triggers(
    object_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    rows = await record_triggers.list_triggers(s, object_id)
    return {"items": [await record_triggers.describe(s, p, obj, t) for t in rows]}


@router.post("/{object_id}/record-triggers", status_code=201)
async def create_trigger(
    object_id: str,
    body: RecordTriggerSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    item = await record_triggers.save(s, p, obj, body)
    await s.commit()
    return await record_triggers.describe(s, p, obj, item)


@router.put("/{object_id}/record-triggers/{trigger_id}")
async def update_trigger(
    object_id: str,
    trigger_id: str,
    body: RecordTriggerSpec,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    obj = await objects.access.load(s, p, object_id)
    item = await record_triggers.save(s, p, obj, body, trigger_id)
    await s.commit()
    return await record_triggers.describe(s, p, obj, item)


@router.delete("/{object_id}/record-triggers/{trigger_id}", status_code=204)
async def delete_trigger(
    object_id: str,
    trigger_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await record_triggers.delete_trigger(s, p, object_id, trigger_id)
    await s.commit()


@router.get("/{object_id}/record-triggers/{trigger_id}/runs")
async def trigger_runs(
    object_id: str,
    trigger_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Ostatnie uruchomienia wyzwalacza: rekord, zdarzenie, przebieg albo powód, dla którego nie wystartował."""
    await record_triggers.get_trigger(s, object_id, trigger_id)
    items, total = await record_triggers.list_runs(s, trigger_id, limit, offset)
    return {"items": items, "total": total}
