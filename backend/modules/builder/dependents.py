# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależności elementów: kto używa elementu, który agent chce usunąć (narzędzia nie robią kaskady)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import agents, objects, pages, processes, triggers


def _process_specs(rows: list[processes.Process]) -> list[tuple[str, processes.ProcessSpec]]:
    return [(p.name, processes.ProcessSpec.model_validate(p.spec)) for p in rows]


async def users_of(s: AsyncSession, kind: str, resource_id: str) -> list[str]:
    """Czytelne nazwy elementów, które używają danego elementu (puste = można usunąć)."""
    found: list[str] = []
    if kind == "service":
        for skill in await s.scalars(select(agents.LibrarySkill)):
            if any(t.get("service_id") == resource_id for t in skill.tools or []):
                found.append(f"skill „{skill.name}”")
    elif kind == "trigger":
        svc = await triggers.get(s, resource_id)
        for name, spec in _process_specs(await processes.list_processes(s)):
            if spec.trigger.kind == "event" and spec.trigger.event == svc.event_name:
                found.append(f"proces „{name}” (start ze zdarzenia {svc.event_name})")
    elif kind == "process":
        for name, spec in _process_specs(await processes.list_processes(s)):
            if any(st.process_id == resource_id for st in spec.steps):
                found.append(f"proces „{name}”")
        rows, _ = await pages.search(s, limit=10_000)
        found += [f"strona „{p.name}”" for p in rows if resource_id in pages.linked_processes(p)]
    elif kind == "page":
        rows, _ = await pages.search(s, limit=10_000)
        for page in rows:
            used = [*(page.components or []), *(page.published_components or [])]
            if page.id != resource_id and (
                page.parent_id == resource_id
                or any(c.get("open_page_id") == resource_id for c in used)
                or any(
                    i.get("link") == f"page:{resource_id}" for c in used for i in c.get("items", [])
                )
            ):
                found.append(f"strona „{page.name}”")
    elif kind == "object":
        for name, spec in _process_specs(await processes.list_processes(s)):
            if spec.trigger.object_id == resource_id or any(
                st.object_id == resource_id for st in spec.steps
            ):
                found.append(f"proces „{name}”")
        rows, _ = await pages.search(s, limit=10_000)
        for page in rows:
            if any(c.get("object_id") == resource_id for c in page.components or []):
                found.append(f"strona „{page.name}”")
        objs, _ = await objects.search(s, limit=10_000)
        for obj in objs:
            if obj.id != resource_id and any(
                f.get("ref_object") == resource_id for f in obj.fields or []
            ):
                found.append(f"obiekt „{obj.name}”")
    elif kind == "agent":
        found += [f"proces „{n}”" for n in await processes.using_agent(s, resource_id)]
        rows, _ = await pages.search(s, limit=10_000)
        for page in rows:
            used = [*(page.components or []), *(page.published_components or [])]
            if any(c.get("type") == "chat" and c.get("agent_id") == resource_id for c in used):
                found.append(f"strona „{page.name}”")
    return found


async def ensure_unused(s: AsyncSession, kind: str, resource_id: str) -> None:
    users = await users_of(s, kind, resource_id)
    if users:
        raise DomainError(
            "builder.in_use",
            f"Element jest używany przez: {', '.join(users)}. Usuń najpierw je (od elementów zależnych).",
        )
