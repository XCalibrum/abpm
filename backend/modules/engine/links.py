# SPDX-License-Identifier: LicenseRef-ABPM
"""Procesy uruchomione z kontekstem rekordu: zapis powiązań, lista powiązana rekordu i narzędzie MCP ``record_runs``.

Przebieg wiąże się z rekordem, gdy rekord jest parametrem procesu (``input``), dołączono go przy starcie
(``attached``) albo krok procesu go założył lub zmienił (``created``, ``updated``). Powiązanie trzyma migawkę danych
rekordu z tej chwili (poufne pola zamaskowane), więc widać, w jakim stanie rekord był, gdy proces ruszył.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import NotFound
from modules import mcp_gateway, objects
from modules.engine.models import ProcessRun, RunRecord
from modules.identity import Principal, access
from modules.processes import Process, ProcessSpec

TOOL = "record_runs"
MAX_ITEMS = 50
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
    stmt = (
        select(RunRecord, ProcessRun)
        .join(ProcessRun, ProcessRun.id == RunRecord.run_id)
        .where(RunRecord.object_id == object_id, RunRecord.record_id == record_id)
    )
    if viewer is not None and (visible := access.visible_clause(Process, viewer)) is not None:
        stmt = stmt.outerjoin(Process, Process.id == ProcessRun.process_id).where(
            or_(ProcessRun.owner_id == viewer.user_id, and_(Process.id.is_not(None), visible))
        )
    rows = (
        await s.execute(
            stmt.order_by(RunRecord.created_at.desc()).limit(max(1, min(limit, MAX_ITEMS)))
        )
    ).all()
    out: list[dict[str, Any]] = []
    for link_row, run in rows:
        step = ProcessSpec.model_validate(run.spec).step(run.current_step or "")
        out.append(
            {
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
                "snapshot": link_row.snapshot,
            }
        )
    return out


STATUS_TEXT = {
    "running": "trwa",
    "waiting_human": "czeka na człowieka",
    "waiting_time": "czeka na termin",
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
