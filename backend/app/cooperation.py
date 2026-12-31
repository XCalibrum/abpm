# SPDX-License-Identifier: LicenseRef-ABPM
"""Wpięcie obecności (A45): które elementy są śledzone, kto je widzi i edytuje oraz zdarzenia na żywo."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules import agents, form_library, human, objects, pages, presence, processes
from modules.identity import Permission, Principal, access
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


async def _skill(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    await agents.skill_for(s, p, element_id, edit=edit)
    return not edit or p.can(Permission.SKILL_MANAGE)


async def _knowledge(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    await agents.knowledge_for(s, p, element_id, edit=edit)
    return not edit or p.can(Permission.SKILL_MANAGE)


async def _object(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    if not (p.can(Permission.OBJECT_VIEW) or p.can(Permission.RECORD_VIEW)):
        return False
    obj = await objects.access.load(s, p, element_id)
    return not edit or (p.can(Permission.OBJECT_MANAGE) and objects.access.can_edit(p, obj))


async def _page(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    await pages.view_for(s, p, element_id)
    return not edit or p.can(Permission.OBJECT_MANAGE)


async def _form_template(s: AsyncSession, p: Principal, element_id: str, edit: bool) -> bool:
    if not p.can(Permission.FORM_USE):
        return False
    item = await form_library.get(s, p, element_id)
    return not edit or access.can_edit(p, item.owner_id)


def wire(hub: LiveHub) -> None:
    presence.ACCESS.update(
        {
            "process": _process,
            "agent": _agent,
            "task": _task,
            "skill": _skill,
            "knowledge": _knowledge,
            "object": _object,
            "page": _page,
            "form_template": _form_template,
        }
    )
    presence.watch(processes.Process, "process")
    presence.watch(agents.Agent, "agent")
    presence.watch(agents.LibrarySkill, "skill")
    presence.watch(agents.LibraryKnowledge, "knowledge")
    presence.watch(objects.ObjectDef, "object")
    presence.watch(pages.Page, "page")
    presence.watch(form_library.FormTemplate, "form_template")
    presence.watch(human.HumanTask, "task")
    hub.changes = presence
