# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „processes”: sprawy asystenta napraw (A26) w rozmowie. Superagent pokazuje, co czeka na decyzję,
a decyzję podejmuje człowiek, którego przepustką pracuje agent. Narzędzie niczego nie obchodzi: te same
uprawnienia i walidacje co przyciski w zadaniach (wznowienie wymaga uruchamiania procesów, zmiana procesu edycji)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError, NotFound
from modules import human, identity, mcp_gateway, processes, repair
from modules.builder.helpers import actor_for, audit_write

REPAIR_TOOLS = (
    "builder_list_repair_cases",
    "builder_get_repair_case",
    "builder_resolve_repair_case",
)
PERMISSION = identity.Permission.PROCESS_RUN


def _summary(case: repair.RepairCase) -> dict[str, Any]:
    out = repair.to_dict(case)
    proposal = out["proposal"]
    return {
        "id": out["id"],
        "kind": out["kind"],
        "status": out["status"],
        "process": out["process_name"],
        "step": out["step_title"],
        "error": out["error"][:300],
        "confidence": proposal.get("confidence"),
        "ai": proposal.get("ai"),
        "events": out["events"],
        "resume_task_id": out["resume_task_id"],
        "process_task_id": out["process_task_id"],
        "link": "/tasks",
    }


async def _sees(s: AsyncSession, actor: identity.Principal, case: repair.RepairCase) -> bool:
    if identity.access.is_admin(actor):
        return True
    process = await s.get(processes.Process, case.process_id) if case.process_id else None
    return process is not None and identity.access.can_view(
        actor, process.owner_id, process.visibility, process.id
    )


def repair_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
    listeners: Callable[[], list[human.TaskListener]],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_cases(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            stmt = select(repair.RepairCase).order_by(repair.RepairCase.created_at.desc()).limit(50)
            # sprawę widzi ten, kto widzi proces (jak na ekranie napraw), warunek przed limitem
            visible = identity.access.visible_clause(processes.Process, actor)
            if visible is not None:
                stmt = stmt.where(
                    repair.RepairCase.process_id.in_(select(processes.Process.id).where(visible))
                )
            if not args.get("all"):
                stmt = stmt.where(repair.RepairCase.status.in_(repair.OPEN_STATUSES))
            return {"items": [_summary(c) for c in await s.scalars(stmt)]}

    async def get_case(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            case = await s.get(repair.RepairCase, str(args.get("case_id") or ""))
            if case is None or not await _sees(s, actor, case):
                raise NotFound("sprawa naprawy", str(args.get("case_id") or ""))
            return repair.to_dict(case)

    async def resolve_case(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        which = str(args.get("task") or "resume")
        decision = str(args.get("decision") or "")
        if which not in ("resume", "process") or decision not in ("approve", "reject"):
            raise DomainError(
                "builder.bad_args",
                "Podaj task (resume albo process) i decision (approve albo reject).",
            )
        values = args.get("values") or {}
        if not isinstance(values, dict):
            raise DomainError("builder.bad_args", "values musi być obiektem.")
        if which == "process" and decision == "approve":
            values = {**values, "mode": str(args.get("mode") or "")}
        async with sessionmaker() as s:
            actor = await actor_for(
                s,
                grant,
                identity.Permission.PROCESS_MANAGE if which == "process" else PERMISSION,
            )
            if not actor.can(identity.Permission.TASK_WORK):
                raise DomainError(
                    "builder.forbidden", "Użytkownik nie ma uprawnienia do wykonywania zadań."
                )
            case = await s.get(repair.RepairCase, str(args.get("case_id") or ""))
            if case is None:
                raise NotFound("sprawa naprawy", str(args.get("case_id") or ""))
            task_id = case.process_task_id if which == "process" else case.resume_task_id
            if not task_id:
                raise DomainError("builder.bad_args", "Ta sprawa nie ma takiego zadania.")
            task = await human.complete(
                s,
                actor,
                task_id,
                decision=decision,  # type: ignore[arg-type]
                text=str(args.get("text") or ""),
                values=values,
            )
            audit_write(
                s,
                grant,
                "builder.repair.resolve",
                "process",
                case.process_id,
                case=case.id,
                task=which,
                decision=decision,
            )
            await s.commit()
        for listener in listeners():
            await listener(task)
        async with sessionmaker() as s:
            fresh = await s.get(repair.RepairCase, case.id)
            return {"ok": True, "case": repair.to_dict(fresh) if fresh else None}

    return {
        "builder_list_repair_cases": mcp_gateway.BuiltinTool(
            name="builder_list_repair_cases",
            description=(
                "Lista spraw asystenta napraw, które czekają na decyzję człowieka (błędy startu ze zdarzenia i błędy "
                "w kroku przebiegu). all=true pokazuje też rozstrzygnięte."
            ),
            input_schema={"type": "object", "properties": {"all": {"type": "boolean"}}},
            handler=list_cases,
            read_only=True,
        ),
        "builder_get_repair_case": mcp_gateway.BuiltinTool(
            name="builder_get_repair_case",
            description="Szczegóły sprawy naprawy: błąd, propozycja AI (wartości, pewność, ostrzeżenia, zmiany procesu).",
            input_schema={
                "type": "object",
                "properties": {"case_id": {"type": "string"}},
                "required": ["case_id"],
            },
            handler=get_case,
            read_only=True,
        ),
        "builder_resolve_repair_case": mcp_gateway.BuiltinTool(
            name="builder_resolve_repair_case",
            description=(
                "Decyzja w sprawie naprawy w imieniu użytkownika, tylko na jego wyraźne polecenie. task=resume: "
                "approve wznawia proces z zaproponowanymi danymi (values to poprawki pól), reject odrzuca. "
                "task=process: approve stosuje poprawkę procesu i publikuje (mode: run wykonuje proces od nowa, "
                "continue kontynuuje przebieg, apply tylko zastosuj). Nigdy nie decyduj sam, najpierw pokaż "
                "propozycję i zapytaj."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "task": {"type": "string", "enum": ["resume", "process"]},
                    "decision": {"type": "string", "enum": ["approve", "reject"]},
                    "mode": {"type": "string", "enum": ["run", "continue", "apply"]},
                    "values": {"type": "object"},
                    "text": {"type": "string"},
                },
                "required": ["case_id", "task", "decision"],
            },
            handler=resolve_case,
        ),
    }
