# SPDX-License-Identifier: LicenseRef-ABPM
"""Przykładowe dane kroku do podglądu w edytorze formularza wyniku (drzewo pól do kliknięcia, bez wpisywania ścieżek).

Najpierw dane z ostatniego przebiegu procesu, a gdy go brak, odpowiedzi MOCK narzędzi agenta tego kroku.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from modules import agents, services
from modules.engine import structured
from modules.engine.models import ProcessRun
from modules.processes import ProcessSpec


async def _mock_tools(s: AsyncSession, spec: ProcessSpec, step_id: str) -> list[dict[str, Any]]:
    step = spec.step(step_id)
    if step is not None and step.kind == "service_call" and step.service_id:
        # krok „Wywołaj usługę”: odpowiedź to przykład operacji, bo wywołuje ją sam silnik
        try:
            svc = await services.get(s, step.service_id)
        except NotFound:
            return []
        op = services.operations_of(svc).get(step.service_operation)
        example = (
            None
            if op is None
            else (op.mock_examples[0].body if op.mock_examples else op.response_example)
        )
        if example is None:
            return []
        return [{"operation": step.service_operation, "service": svc.name, "response": example}]
    pool = spec.pool(step.pool) if step else None
    if pool is None or not pool.agent_id:
        return []
    agent = await agents.get(s, pool.agent_id)
    out: list[dict[str, Any]] = []
    for skill_id in agent.spec.get("skills", []):
        skill = await agents.get_skill(s, skill_id)
        for tool in skill.tools:
            svc = await services.get(s, tool["service_id"])
            op = services.operations_of(svc).get(tool["operation"])
            if op is None:
                continue
            example = op.mock_examples[0].body if op.mock_examples else op.response_example
            if example is not None:
                out.append(
                    {"operation": tool["operation"], "service": svc.name, "response": example}
                )
    return out


async def step_samples(
    s: AsyncSession, spec: ProcessSpec, process_id: str, step_id: str
) -> dict[str, Any]:
    """``{"event", "data", "tools": [{operation, response}], "from": "run"|"mock"}`` dla kroku procesu."""
    runs = await s.scalars(
        select(ProcessRun)
        .where(ProcessRun.process_id == process_id, ProcessRun.world_id.is_(None))
        .order_by(ProcessRun.created_at.desc())
        .limit(20)
    )
    event: Any = None
    for run in runs:
        state = run.state or {}
        event = event or state.get("event")
        data = structured.step_data(state, step_id)
        tools = (state.get("tools") or {}).get(step_id) or []
        if data is not None or tools:
            return {
                "event": event,
                "data": data,
                "tools": [{"operation": t["operation"], "response": t["response"]} for t in tools],
                "from": "run",
            }
    return {
        "event": event,
        "data": None,
        "tools": await _mock_tools(s, spec, step_id),
        "from": "mock",
    }
