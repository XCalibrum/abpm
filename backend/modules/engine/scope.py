# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres narzędzi kroku procesu dla uruchomienia agenta (także delegacji z tego kroku)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules.agents import ToolScope
from modules.engine.models import ProcessRun, StepRun
from modules.processes import ProcessSpec
from modules.runtime import AgentRun


async def scope_for_run(s: AsyncSession, run: AgentRun) -> ToolScope | None:
    root = run
    while root.kind == "delegation" and root.parent_run_id:
        parent = await s.get(AgentRun, root.parent_run_id)
        if parent is None:
            return None
        root = parent
    if root.kind != "process" or not root.context_ref or not root.conversation_id:
        return None
    process = await s.get(ProcessRun, root.context_ref)
    rec = await s.get(StepRun, root.conversation_id)
    if process is None or rec is None or rec.step_id in (process.state or {}).get("full_scope", []):
        return None
    step = ProcessSpec.model_validate(process.spec).step(rec.step_id)
    return step.scope if step is not None else None
