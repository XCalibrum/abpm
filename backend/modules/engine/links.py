# SPDX-License-Identifier: LicenseRef-ABPM
"""Procesy uruchomione z kontekstem rekordu: zapis powiązań, lista powiązana rekordu i narzędzie MCP ``record_runs``.

Przebieg wiąże się z rekordem, gdy rekord jest parametrem procesu (``input``), dołączono go przy starcie
(``attached``) albo krok procesu go założył lub zmienił (``created``, ``updated``). Powiązanie trzyma migawkę danych
rekordu z tej chwili (poufne pola zamaskowane), więc widać, w jakim stanie rekord był, gdy proces ruszył.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import defer

from app.core import world
from app.core.errors import NotFound
from modules import mcp_gateway, objects
from modules.engine.models import ProcessRun, RunRecord
from modules.identity import Principal, access
from modules.processes import Process, ProcessSpec

TOOL = "record_runs"
MAX_ITEMS = 50
PAGE_SIZE = 10
MAX_PAGE = 100
ROLES = ("input", "attached", "created", "updated")
ROLE_TEXT = {
    "input": "rekord był parametrem procesu",
    "attached": "rekord dołączono przy starcie",
    "created": "proces założył rekord",
    "updated": "proces zmienił rekord",
}


def tools_for(spec: Any) -> list[str]:
    """Agent z włączonymi danymi z XBPM widzi też, jakie procesy uruchomiono z jego rekordami."""
    return [TOOL] if spec.abpm_data.enabled else []


async def link(
    s: AsyncSession, run_id: str, object_id: str, record_id: str, role: str
) -> RunRecord | None:
    """Zapisuje powiązanie (raz na przebieg, rekord i rolę). Brak rekordu albo obiektu nie przerywa procesu."""
    assert role in ROLES
    if world.current() is not None:
        return None  # próba w bliźniaku nie zostawia śladu przy prawdziwym rekordzie
    known = await s.scalar(
        select(RunRecord.id).where(
            RunRecord.run_id == run_id,
            RunRecord.record_id == record_id,
            RunRecord.role == role,
        )
    )
    if known:
        return None
    try:
        stored = await objects.get(s, object_id)
        obj = objects.live(stored)
        rec = await objects.records.get_record(s, obj, record_id)
    except NotFound:
        return None
    key = objects.records.title_key(obj)
    label = " ".join(str((key and rec.data.get(key)) or rec.id).split())[:160]
    row = RunRecord(
        run_id=run_id,
        object_id=object_id,
        record_id=record_id,
        role=role,
        label=label,
        snapshot=objects.vectors.public_data(stored, rec.data),
    )
    s.add(row)
    await s.flush()
    return row


def _scope(
    object_id: str, record_id: str, viewer: Principal | None
) -> Select[RunRecord, ProcessRun]:
    """Powiązania rekordu z przebiegami. Z ``viewer`` tylko przebiegi własne i procesów, które ta osoba widzi."""
    stmt = (
        select(RunRecord, ProcessRun)
        .options(defer(ProcessRun.state), defer(ProcessRun.input))  # duże, lista ich nie pokazuje
        .join(ProcessRun, ProcessRun.id == RunRecord.run_id)
        .where(RunRecord.object_id == object_id, RunRecord.record_id == record_id)
    )
    if viewer is not None and (visible := access.visible_clause(Process, viewer)) is not None:
        stmt = stmt.outerjoin(Process, Process.id == ProcessRun.process_id).where(
            or_(ProcessRun.owner_id == viewer.user_id, and_(Process.id.is_not(None), visible))
        )
    return stmt


def _item(link_row: RunRecord, run: ProcessRun, *, snapshot: bool) -> dict[str, Any]:
    step = ProcessSpec.model_validate(run.spec).step(run.current_step or "")
    item: dict[str, Any] = {
        "id": link_row.id,
        "run_id": run.id,
        "process_id": run.process_id,
        "process": run.name,
        "status": run.status,
        "current_step": step.title if step else None,
        "summary": run.summary,
        "error": run.error,
        "role": link_row.role,
        "linked_at": link_row.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }
    if snapshot:
        item["snapshot"] = link_row.snapshot
    return item


async def for_record(
    s: AsyncSession,
    object_id: str,
    record_id: str,
    *,
    limit: int = MAX_ITEMS,
    viewer: Principal | None = None,
) -> list[dict[str, Any]]:
    """Procesy powiązane z rekordem, najnowsze pierwsze. Stan przebiegu jest bieżący, ``snapshot`` z chwili powiązania.
    Z ``viewer`` tylko przebiegi własne i procesów, które ta osoba widzi (jak lista przebiegów)."""
    stmt = _scope(object_id, record_id, viewer)
    rows = (
        await s.execute(
            stmt.order_by(RunRecord.created_at.desc()).limit(max(1, min(limit, MAX_ITEMS)))
        )
    ).all()
    return [_item(link_row, run, snapshot=True) for link_row, run in rows]


async def page_for_record(
    s: AsyncSession,
    object_id: str,
    record_id: str,
    *,
    limit: int = PAGE_SIZE,
    offset: int = 0,
    process_id: str | None = None,
    viewer: Principal | None = None,
) -> dict[str, Any]:
    """Strona powiązań rekordu (najnowsze pierwsze) bez migawek, opcjonalnie tylko jednego procesu. Migawkę czyta ``snapshot_of``."""
    stmt = _scope(object_id, record_id, viewer)
    if process_id:
        stmt = stmt.where(ProcessRun.process_id == process_id)
    total = await s.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = (
        await s.execute(
            stmt.order_by(RunRecord.created_at.desc())
            .limit(max(1, min(limit, MAX_PAGE)))
            .offset(max(0, offset))
        )
    ).all()
    return {
        "items": [_item(link_row, run, snapshot=False) for link_row, run in rows],
        "total": total,
    }


async def summary_for_record(
    s: AsyncSession, object_id: str, record_id: str, *, viewer: Principal | None = None
) -> list[dict[str, Any]]:
    """Powiązania rekordu zebrane per proces: liczba przebiegów, rozkład stanów i ostatni przebieg. Bez ładowania migawek."""
    sub = _scope(object_id, record_id, viewer).with_only_columns(
        RunRecord.id,
        RunRecord.created_at,
        ProcessRun.process_id,
        ProcessRun.name,
        ProcessRun.status,
    )
    rows = (await s.execute(sub.order_by(RunRecord.created_at.desc()))).all()
    groups: dict[str, dict[str, Any]] = {}
    for _id, created, process_id, name, status in rows:
        g = groups.setdefault(
            process_id or "",
            {
                "process_id": process_id,
                "process": name,
                "total": 0,
                "statuses": {},
                "last_at": created.isoformat(),
                "last_status": status,
            },
        )
        g["total"] += 1
        g["statuses"][status] = g["statuses"].get(status, 0) + 1
    return list(groups.values())


async def snapshot_of(
    s: AsyncSession,
    link_id: str,
    object_id: str,
    record_id: str,
    *,
    viewer: Principal | None = None,
) -> dict[str, Any]:
    """Migawka rekordu z chwili jednego powiązania (ładowana dopiero na żądanie). Obowiązuje ta sama widoczność co lista."""
    stmt = _scope(object_id, record_id, viewer).where(RunRecord.id == link_id)
    row = (await s.execute(stmt)).first()
    if row is None:
        raise NotFound("powiązanie z rekordem", link_id)
    return dict(row[0].snapshot)


STATUS_TEXT = {
    "running": "trwa",
    "waiting_human": "czeka na człowieka",
    "waiting_time": "czeka na termin",
    "paused": "zatrzymany",
    "succeeded": "zakończony powodzeniem",
    "failed": "zakończony błędem",
    "cancelled": "anulowany",
}


def format_items(items: list[dict[str, Any]]) -> str:
    """Lista dla agenta: proces, bieżący stan przebiegu i stan rekordu przy powiązaniu."""
    if not items:
        return "Żaden proces nie był uruchomiony z tym rekordem."
    blocks = []
    for i in items:
        head = (
            f"[{i['linked_at'][:16].replace('T', ' ')}] Proces „{i['process']}”: "
            f"{STATUS_TEXT.get(i['status'], i['status'])}"
        )
        if i["current_step"] and i["status"] not in ("succeeded", "failed", "cancelled"):
            head += f" (krok „{i['current_step']}”)"
        lines = [head + f", {ROLE_TEXT.get(i['role'], i['role'])}, przebieg /runs/{i['run_id']}"]
        if i["summary"]:
            lines.append(f"Zadanie: {i['summary']}")
        if i["error"]:
            lines.append(f"Błąd: {i['error'][:300]}")
        if i["snapshot"]:
            lines.append(
                "Stan rekordu w tej chwili: "
                + "; ".join(f"{k}: {str(v)[:200]}" for k, v in i["snapshot"].items())
            )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def builtins(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, mcp_gateway.BuiltinTool]:
    """``record_runs`` (rejestrowane w ``app/wiring.py``)."""

    async def record_runs(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        async with sessionmaker() as s:
            found = await objects.abpm_data.accessible_record(
                s, grant, str(args.get("record_id", ""))
            )
            if isinstance(found, str):
                return found
            obj, rec = found
            try:
                limit = int(args.get("limit", 10))
            except (TypeError, ValueError):
                limit = 10
            return format_items(await for_record(s, obj.id, rec.id, limit=limit))

    return {
        TOOL: mcp_gateway.BuiltinTool(
            name=TOOL,
            description=(
                "Procesy uruchomione z kontekstem rekordu obiektu XBPM: nazwa procesu, czy trwa albo jak się zakończył, "
                "na jakim kroku stoi oraz jaki był stan rekordu w chwili startu. Użyj przed podjęciem pracy nad rekordem, "
                "żeby wiedzieć, co już z nim robiono. record_id pochodzi z objects_search."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "record_id": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_ITEMS},
                },
                "required": ["record_id"],
            },
            handler=record_runs,
            read_only=True,
        )
    }
