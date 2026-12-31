# SPDX-License-Identifier: LicenseRef-ABPM
"""API procesów: lista, definicja (zapis w całości), wersje, duplikat."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing, script
from app.core.errors import Conflict
from app.deps import db_session
from modules.identity import Permission, Principal, Visibility
from modules.identity import library as shared
from modules.identity.deps import current_user, require
from modules.processes import service
from modules.processes.models import Process
from modules.processes.spec import ProcessSpec

router = APIRouter(
    prefix="/processes", tags=["processes"], route_class=shared.audited_route(Process)
)
manage = require(Permission.PROCESS_MANAGE)


class ProcessIn(BaseModel):
    """Nowy proces: nazwa i opis — poole i kroki dodaje się w edytorze."""

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


@router.get("")
async def list_processes(
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    q: str = "",
    ids: str = "",
    exclude: str = "",
    first_trigger: Literal["", "process"] = "",
    startable: bool = False,
    limit: int | None = Query(default=None, ge=0, le=listing.MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    in_folder: str | None = None,
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = Query(default=None, alias="dir"),
    trigger: str = Query(default="", max_length=100),
    human_tasks: bool | None = None,
    published: bool | None = None,
    agent: str = Query(default="", max_length=2000),
    actor: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Procesy widoczne dla użytkownika: ``scope`` = all | mine | public, opcjonalnie folder (``root`` — główny), tag, nazwa.
    Filtry: ``trigger`` (element startowy), ``human_tasks``, ``published``, ``agent`` (id agenta w torze).
    ``startable=true`` zostawia tylko te, które można uruchomić ręcznie (opublikowane, bez uwag, start inny niż
    proces i zdarzenie). ``first_trigger=process`` daje procesy pomocnicze na początek. ``ids`` i ``exclude`` (po przecinku), ``in_folder``, ``letter``, ``sort``, ``dir``, ``limit`` i ``offset``
    działają jak na liście agentów. Bez ``limit`` wychodzi najwyżej 200 pozycji (``total`` mówi, ile jest, reszta przez ``offset``). Z ``limit`` ``folder_id=root`` obejmuje też procesy z niewidocznych folderów."""
    listing.only(trigger, ("manual", "form", "event", "object", "process"), "trigger")
    if folder_id == "root" and limit is not None and in_folder is None:
        in_folder, folder_id = "root", None
    found = await service.page_processes(
        s,
        actor,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        ids=listing.id_set(ids) if ids else None,
        exclude=listing.id_set(exclude),
        filters=service.ProcessFilters(
            trigger=trigger, human_tasks=human_tasks, published=published, agent_id=agent
        ),
        first_trigger=first_trigger,
        startable=startable,
        in_folder=in_folder,
        q=q,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=listing.MAX_PAGE if limit is None else limit,
        offset=offset,
    )
    return {
        "items": await service.summaries(s, found.items),
        "total": found.total,
        "letters": found.letters,
        "folder_counts": found.folder_counts,
        "all_total": found.all_total,
    }


@router.post("", status_code=201)
async def create_process(
    body: ProcessIn, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    spec = ProcessSpec(name=body.name.strip(), description=body.description.strip())
    process = await service.create(s, p, spec)
    await s.commit()
    return await service.detail(s, process)


class ScriptIn(BaseModel):
    script: str = Field(max_length=script.MAX_SCRIPT_CHARS)


class ScriptRunIn(ScriptIn):
    data: dict[str, Any] = Field(default_factory=dict)


@router.post("/script/check")
async def check_script(body: ScriptIn, _: Principal = Depends(manage)) -> dict[str, Any]:
    """Uwagi do kodu kroku „Skrypt” (składnia, nieznane nazwy), bez uruchamiania ``main``."""
    return {"problems": await script.check_script(body.script)}


@router.post("/script/format")
async def format_script(body: ScriptIn, _: Principal = Depends(manage)) -> dict[str, str]:
    return {"script": await script.format_script(body.script)}


@router.post("/script/run")
async def run_script(body: ScriptRunIn, _: Principal = Depends(manage)) -> dict[str, Any]:
    """Próba kodu na danych podanych w edytorze. Starlark nie ma skutków, więc nic nie zostaje."""
    return {"result": await script.run_script(body.script, body.data)}


@router.get("/accepting-record/{object_id}")
async def accepting_record(
    object_id: str,
    p: Principal = Depends(require(Permission.PROCESS_RUN)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Procesy, które można uruchomić na rekordzie tego obiektu (przycisk „Uruchom proces” przy rekordzie)."""
    return {"items": await service.accepting_record(s, p, object_id)}


@router.get("/{process_id}")
async def get_process(
    process_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.detail(s, await service.get_for(s, p, process_id))


@router.put("/{process_id}")
async def update_process(
    process_id: str,
    body: ProcessSpec,
    base: str | None = Query(default=None, max_length=32),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await service.get_for(s, p, process_id, edit=True)
    process = await service.update(s, p, process_id, body, base=base, allow_shell=True)
    await s.commit()
    return await service.detail(s, process)


@router.delete("/{process_id}", status_code=204)
async def delete_process(
    process_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.get_for(s, p, process_id, edit=True)
    await service.delete(s, p, process_id)
    await s.commit()


@router.post("/{process_id}/duplicate", status_code=201)
async def duplicate_process(
    process_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get_for(
        s, p, process_id
    )  # kopię może zrobić każdy, kto proces widzi (nowy właściciel, prywatna)
    process = await service.duplicate(s, p, process_id)
    await s.commit()
    return await service.detail(s, process)


class MetaIn(BaseModel):
    visibility: Visibility | None = None
    folder_id: str | None = Field(default=None, max_length=36)
    clear_folder: bool = False
    tags: list[str] | None = Field(default=None, max_length=50)


@router.patch("/{process_id}/meta")
async def process_meta(
    process_id: str,
    body: MetaIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Widoczność, folder i tagi procesu. Publikacja wymaga publicznych agentów i podprocesów."""
    process = await service.get_for(s, p, process_id, edit=True)
    if body.visibility == "public" and process.visibility != "public":
        found = await service.publish_issues(s, process)
        if found:
            raise Conflict(
                "processes.publish_blocked",
                "Nie można opublikować: " + " ".join(i.message for i in found),
            )
    await shared.set_meta(
        s,
        p,
        process,
        visibility=body.visibility,
        folder_id=None if body.clear_folder else (body.folder_id if body.folder_id else False),
        tags=body.tags,
    )
    await s.commit()
    return await service.detail(s, process)


publish_perm = require(Permission.PROCESS_PUBLISH)


class PublishIn(BaseModel):
    note: str = Field(default="", max_length=500)


@router.get("/{process_id}/versions")
async def list_versions(
    process_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    process = await service.get_for(s, p, process_id)
    rows = await service.versions(s, process_id)
    names = await shared.user_names(s, rows)
    return {
        "published_version": process.published_version,
        "items": [
            {
                "version": v.version,
                "note": v.note,
                "created_at": v.created_at.isoformat(),
                "created_by": (
                    {"id": v.created_by, "name": names[v.created_by]}
                    if v.created_by in names
                    else None
                ),
            }
            for v in rows
        ],
    }


@router.get("/{process_id}/versions/{version}")
async def get_version(
    process_id: str,
    version: int,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await service.get_for(s, p, process_id)
    return await service.version_detail(s, process_id, version)


@router.post("/{process_id}/publish")
async def publish_process(
    process_id: str,
    body: PublishIn,
    p: Principal = Depends(publish_perm),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Szkic staje się nową opublikowaną wersją (422 z listą uwag, gdy proces nie jest gotowy)."""
    await service.get_for(s, p, process_id, edit=True)
    process = await service.publish(s, p, process_id, body.note, allow_shell=True)
    await s.commit()
    return await service.detail(s, process)


@router.post("/{process_id}/versions/{version}/restore")
async def restore_version(
    process_id: str,
    version: int,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Definicja wybranej wersji trafia do szkicu, bez publikacji."""
    await service.get_for(s, p, process_id, edit=True)
    process = await service.restore(s, p, process_id, version)
    await s.commit()
    return await service.detail(s, process)


@router.post("/{process_id}/discard-draft")
async def discard_draft(
    process_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Szkic wraca do wersji opublikowanej."""
    await service.get_for(s, p, process_id, edit=True)
    process = await service.discard_draft(s, p, process_id)
    await s.commit()
    return await service.detail(s, process)


@router.get("/{process_id}/diff")
async def diff_versions(
    process_id: str,
    from_version: int | None = Query(default=None, alias="from"),
    to_version: int | None = Query(default=None, alias="to"),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zmiany kroków, przejść i pól między wersjami. Brak ``from``/``to`` oznacza szkic."""
    await service.get_for(s, p, process_id)
    return await service.diff(s, process_id, from_version, to_version)
