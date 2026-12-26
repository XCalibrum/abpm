# SPDX-License-Identifier: LicenseRef-ABPM
"""Wpięcie obecności (A45): które elementy są śledzone, kto je widzi i edytuje oraz zdarzenia na żywo."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules import agents, human, presence, processes
from modules.identity import Permission, Principal
from modules.runtime import LiveHub


async def _process(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    await processes.get_for(s, p, element_id, edit=edit)
    return not edit or p.can(Permission.PROCESS_MANAGE)


async def _agent(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    await agents.get_for(s, p, element_id, edit=edit)
    return not edit or p.can(Permission.AGENT_MANAGE)


async def _task(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    task = await human.get(s, element_id, p)
    return not edit or (p.can(Permission.TASK_WORK) and human.can_decide(task, p))


def wire(hub: LiveHub) -> None:
    presence.ACCESS.update({"process": _process, "agent": _agent, "task": _task})
    presence.watch(processes.Process, "process")
    presence.watch(human.HumanTask, "task")
    hub.changes = presence
