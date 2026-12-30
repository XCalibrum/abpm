# SPDX-License-Identifier: LicenseRef-ABPM
"""API zadań człowieka: lista, szczegóły, odpowiedź."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session, get_container
from app.wiring import Container
from modules import audit
from modules.human import claims, draft, service
from modules.human.models import HumanTask
from modules.human.service import Decision
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require

router = APIRouter(prefix="/tasks", tags=["human"])
work = require(Permission.TASK_WORK)


class CompleteIn(BaseModel):
    decision: Decision | None = None
    text: str = Field(default="", max_length=service.MAX_TEXT + 1000)
    values: dict[str, Any] = Field(default_factory=dict)


PAGE_MAX = 200


@router.get("")
async def list_tasks(
    all: bool = False,
    run_id: str | None = None,
    order: Literal["newest", "oldest"] = "newest",
    q: str = Query(default="", max_length=100),
    process: list[str] | None = Query(default=None, max_length=200),
    limit: int = Query(default=PAGE_MAX, ge=1, le=PAGE_MAX),
    offset: int = Query(default=0, ge=0),
    around: str | None = Query(default=None, max_length=36),
    count: bool = False,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona zadań. ``total`` liczy wszystkie pasujące, ``around`` zwraca stronę ze wskazanym zadaniem,
    ``processes`` i ``total_all`` podsumowują całą skrzynkę (bez szukania i filtrów). ``count`` oddaje samą
    liczbę (licznik przy menu)."""
    mine = service.TaskFilter(p, open_only=not all, run_id=run_id, q=q, process=process)
    total = await service.count_tasks(s, mine)
    if count:
        return {"items": [], "total": total}
    oldest = order == "oldest"
    if around and (at := await service.position(s, mine, around, oldest_first=oldest)) is not None:
        offset = at - at % limit
    if offset >= total:  # strona zniknęła, gdy zadania zamknięto: pokazujemy ostatnią
        offset = max(total - 1, 0) // limit * limit
    tasks = await service.list_tasks(
        s,
        open_only=not all,
        run_id=run_id,
        viewer=p,
        oldest_first=oldest,
        q=q,
        process=process,
        limit=limit,
        offset=offset,
    )
    names = await service.run_names(s, [t.run_id for t in tasks])
    holders = await claims.names(s, [h for t in tasks if (h := claims.holder(t))])
    siblings = await service.same_run(s, tasks, p)
    looped = await service.in_loop(s, tasks)
    processes = await service.process_counts(s, service.TaskFilter(p, open_only=not all))
    return {
        "items": [
            {
                **service.to_dict(t),
                "claim": claims.to_dict(t, p, holders),
                "process_name": names.get(t.run_id, ""),
                "can_decide": service.can_decide(t, p),
                "same_run": siblings.get(t.id),
                "in_loop": t.id in looped,
            }
            for t in tasks
        ],
        "total": total,
        "offset": offset,
        "processes": [{"name": name, "count": n} for name, n in processes],
        "total_all": sum(n for _, n in processes),
    }


results_router = APIRouter(prefix="/results", tags=["human"])


@results_router.get("")
async def list_results(
    unread: bool = False,
    q: str = "",
    run_id: str | None = None,
    process: str = "",
    status: str = "",
    subject: str = "",
    folder: str = "",
    limit: int = 20,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    rows, total = await service.list_results(
        s,
        p,
        unread=unread,
        q=q,
        run_id=run_id,
        process=process,
        status=status,
        subject=subject,
        folder=folder,
        limit=limit,
        offset=offset,
    )
    return {
        "items": [service.result_to_dict(r) for r in rows],
        "total": total,
        "unread": await service.unread_count(s, p),
        "processes": await service.result_processes(s, p),
        "folders": await service.result_folders(s, p),
        "folder_counts": await service.own_folder_counts(s, p),
        "statuses": await service.result_statuses(s, p),
    }


class ShelfIn(BaseModel):
    process: str = Field(max_length=120)
    label: str = Field(default="", max_length=120)


class MoveIn(BaseModel):
    folder_id: str | None = Field(default=None, max_length=36)
    process: str | None = Field(default=None, max_length=120)


@results_router.put("/shelves", status_code=204)
async def rename_shelf(
    body: ShelfIn, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> None:
    """Własna nazwa folderu wyników procesu (pusta przywraca nazwę procesu)."""
    await service.rename_shelf(s, p, body.process, body.label)
    await s.commit()


@results_router.post("/{result_id}/move")
async def move_result(
    result_id: str,
    body: MoveIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    result = await service.move_result(
        s, p, result_id, folder_id=body.folder_id, process=body.process
    )
    await s.commit()
    return service.result_to_dict(result)


@results_router.get("/{result_id}")
async def get_result(
    result_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return service.result_to_dict(await service.get_result(s, p, result_id), full=True)


class ResultNameIn(BaseModel):
    name: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=2000)


@results_router.put("/{result_id}")
async def rename_result(
    result_id: str,
    body: ResultNameIn,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    result = await service.rename_result(s, p, result_id, name=body.name, note=body.note)
    await s.commit()
    return service.result_to_dict(result, full=True)


@results_router.post("/{result_id}/read", status_code=204)
async def read_result(
    result_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> None:
    await service.mark_read(s, p, result_id)
    await s.commit()


@router.get("/{task_id}")
async def get_task(
    task_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    task = await service.get(s, task_id, p)
    return {**service.to_dict(task), "can_decide": service.can_decide(task, p)}


class DraftIn(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    records: dict[str, dict[str, dict[str, Any]]] = Field(default_factory=dict)


@router.patch("/{task_id}/draft")
async def save_draft(
    task_id: str,
    body: DraftIn,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Tylko zmienione pola: szkic widzi asystent, a człowiek nie traci pracy po odświeżeniu."""
    task = await service.get_to_decide(s, task_id, p)
    await _not_taken(s, p, task)
    await draft.save(s, task, body.values, body.records)
    return service.to_dict(task)


class DecisionIn(BaseModel):
    accept: bool


@router.post("/{task_id}/proposals/{proposal_id}")
async def decide_proposal(
    task_id: str,
    proposal_id: str,
    body: DecisionIn,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zgoda albo odmowa na zmianę zaproponowaną przez asystenta. Tylko człowiek."""
    task = await service.get_to_decide(s, task_id, p)
    await _not_taken(s, p, task)
    await draft.decide(s, task, proposal_id, body.accept)
    audit.record(
        s,
        action="task.proposal_accept" if body.accept else "task.proposal_reject",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="task",
        target_id=task.id,
        run_id=None,
        data={"proposal": proposal_id},
    )
    await s.commit()
    return service.to_dict(task)


async def _not_taken(s: AsyncSession, p: Principal, task: HumanTask) -> None:
    """Szkic i propozycje zmienia tylko przyjmujący (albo ktokolwiek, gdy zadanie jest wolne)."""
    who = claims.holder(task)
    if who not in (None, p.user_id):
        raise await claims.taken_error(s, task)


async def _claim_view(s: AsyncSession, p: Principal, task: HumanTask) -> dict[str, Any]:
    who = claims.holder(task)
    known = await claims.names(s, [who] if who else [])
    return {
        "status": task.status,
        "claim": claims.to_dict(task, p, known),
        "shared": await claims.is_shared(s, task),
        "can_decide": service.can_decide(task, p),
    }


class ClaimIn(BaseModel):
    #: przejęcie: identyfikator osoby, od której świadomie przejmujemy zadanie
    take_from: str | None = Field(default=None, max_length=36)


@router.get("/{task_id}/claim")
async def get_claim(
    task_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await _claim_view(s, p, await service.get(s, task_id, p))


@router.post("/{task_id}/claim")
async def claim_task(
    task_id: str,
    body: ClaimIn,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    task = await service.get_to_decide(s, task_id, p)
    await claims.claim(s, p, task, take_from=body.take_from)
    await s.commit()
    return await _claim_view(s, p, task)


@router.post("/{task_id}/claim/renew")
async def renew_claim(
    task_id: str, p: Principal = Depends(work), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    task = await service.get_to_decide(s, task_id, p)
    await claims.renew(s, p, task)
    await s.commit()
    return await _claim_view(s, p, task)


@router.delete("/{task_id}/claim")
async def release_claim(
    task_id: str, p: Principal = Depends(work), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    task = await service.get_to_decide(s, task_id, p)
    await claims.release(s, p, task)
    await s.commit()
    return await _claim_view(s, p, task)


@router.post("/{task_id}/complete")
async def complete_task(
    task_id: str,
    body: CompleteIn,
    p: Principal = Depends(work),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    task = await service.complete(
        s, p, task_id, decision=body.decision, text=body.text, values=body.values
    )
    await s.commit()
    for listener in c.task_listeners:  # silnik wznawia proces (A15)
        await listener(task)
    return service.to_dict(task)
