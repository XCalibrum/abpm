# SPDX-License-Identifier: LicenseRef-ABPM
"""Delegacja zadań do sub-agentów: narzędzia MCP ``delegate_to_agent`` i ``list_sub_agents``.

Sub-agent działa jako zwykły, osobny przebieg (``AgentRun`` z ``parent_run_id``), z własnymi zdarzeniami,
kosztem i audytem. Wynik wraca do rodzica jako wynik narzędzia, a w strumieniu rodzica zostają zdarzenia
``delegation`` (start i koniec) z odnośnikiem do przebiegu dziecka.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.redaction import redact_message
from modules import agents, mcp_gateway, settings
from modules.runtime.models import ACTIVE, AgentRun

if TYPE_CHECKING:
    from modules.runtime.manager import RunManager

DELEGATE = "delegate_to_agent"
LIST = "list_sub_agents"
EVENT = "delegation"
MAX_TASK = 50_000
MAX_RESULT = 50_000
#: sprawdzenie limitów i start sub-agenta razem, żeby równoległe wywołania nie przekroczyły limitu
_start_lock = asyncio.Lock()


def tools_for(spec: agents.AgentSpec) -> list[str]:
    """Narzędzia delegacji trafiają do przepustki tylko agentowi, który ma sub-agentów."""
    return [DELEGATE, LIST] if spec.sub_agents else []


async def _targets(s: AsyncSession, spec: agents.AgentSpec) -> list[dict[str, str]]:
    out = []
    for ref in spec.sub_agents:
        row = await s.get(agents.Agent, ref.agent_id)
        if row is None:
            continue  # usunięty po zapisie: pomijamy, rodzic go nie zobaczy
        sub = agents.AgentSpec.model_validate(row.spec)
        out.append({"id": row.id, "name": row.name, "role": sub.role, "hint": ref.hint})
    return out


async def prompt_hint(s: AsyncSession, spec: agents.AgentSpec) -> str:
    """Sekcja promptu rodzica: kim są sub-agenci i kiedy im zlecać."""
    targets = await _targets(s, spec)
    if not targets:
        return ""
    lines = []
    for t in targets:
        line = f"- {t['name']}"
        if t["role"]:
            line += f" ({t['role']})"
        if t["hint"]:
            line += f": {t['hint']}"
        lines.append(line)
    return (
        "\n\n# Sub-agenci\nMożesz zlecać zadania innym agentom narzędziem `delegate_to_agent` "
        "(argumenty `agent` i `task`). Sub-agent nie widzi Twojej rozmowy, więc opisz zadanie "
        "w całości i podaj potrzebne dane. Wynik wraca do Ciebie jako wynik narzędzia.\n"
        + "\n".join(lines)
    )


def _find(targets: list[dict[str, str]], key: str) -> dict[str, str] | None:
    key = key.strip().lower()
    return next((t for t in targets if key in (t["id"].lower(), t["name"].lower())), None)


def builtins(manager: RunManager) -> dict[str, mcp_gateway.BuiltinTool]:
    sessionmaker = manager.sessionmaker

    async def list_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            parent = await _parent(s, grant)
            spec = await agents.get_version(s, parent.agent_id, parent.agent_version)
            return {"sub_agents": await _targets(s, spec)}

    async def delegate_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        task = str(args.get("task", "")).strip()
        if not task:
            raise DomainError("runs.delegate_empty", "Opisz zadanie dla sub-agenta (pole `task`).")
        async with _start_lock, sessionmaker() as s:
            parent = await _parent(s, grant)
            spec = await agents.get_version(s, parent.agent_id, parent.agent_version)
            targets = await _targets(s, spec)
            target = _find(targets, str(args.get("agent", "")))
            if target is None:
                names = ", ".join(t["name"] for t in targets) or "brak"
                raise DomainError(
                    "runs.delegate_unknown",
                    f"Ten agent nie jest Twoim sub-agentem. Dostępni sub-agenci: {names}.",
                )
            max_depth = int(await settings.get_value(s, settings.MAX_DELEGATION_DEPTH))
            max_count = int(await settings.get_value(s, settings.MAX_DELEGATIONS))
            if parent.depth + 1 > max_depth:
                raise DomainError(
                    "runs.delegate_depth",
                    f"Przekroczono maksymalną głębokość delegacji ({max_depth}). Wykonaj to zadanie sam.",
                )
            used = await s.scalar(
                select(func.count())
                .select_from(AgentRun)
                .where(AgentRun.parent_run_id == parent.id)
            )
            if (used or 0) >= max_count:
                raise DomainError(
                    "runs.delegate_limit",
                    f"Przekroczono limit delegacji w jednym przebiegu ({max_count}). Wykonaj resztę sam.",
                )
            # sub-agenci omijają pulę przebiegów (rodzic czeka na nich, trzymając miejsce), więc ich liczba u jednego
            # właściciela ma własny limit równy puli, niezależnie od kształtu drzewa delegacji
            busy = await s.scalar(
                select(func.count())
                .select_from(AgentRun)
                .where(
                    AgentRun.owner_id == parent.owner_id,
                    AgentRun.kind == "delegation",
                    AgentRun.status.in_(ACTIVE),
                )
            )
            limit = int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS))
            if (busy or 0) >= limit:
                raise DomainError(
                    "runs.delegate_busy",
                    f"Pracuje już {busy} sub-agentów (limit {limit}). Poczekaj na ich wyniki albo wykonaj "
                    "zadanie sam.",
                )
            parent_id, owner_id = parent.id, parent.owner_id
            await s.close()  # bez otwartej transakcji przy zapisie nowego przebiegu
            child = await manager.start(
                agent_id=target["id"],
                prompt=task[:MAX_TASK],
                owner_id=owner_id,
                parent_run_id=parent_id,
                delegation_task=task[:MAX_TASK],
            )
        base = {
            "child_run_id": child.id,
            "agent_id": target["id"],
            "agent_name": target["name"],
            "task": redact_message(task, limit=2000),
        }
        await manager.emit(parent_id, EVENT, {**base, "status": "running"})
        await manager.wait(child.id)
        async with sessionmaker() as s:
            done = await manager.get(s, child.id)
            status, result, error = done.status, done.result_text or "", done.error
            cost, turns = done.cost_usd, done.num_turns
        await manager.emit(
            parent_id,
            EVENT,
            {
                **base,
                "status": status,
                "cost_usd": cost,
                "num_turns": turns,
                "result": redact_message(result, limit=2000),
                "error": error,
            },
        )
        if status != "succeeded":
            raise DomainError(
                "runs.delegate_failed",
                f"Sub-agent {target['name']} nie wykonał zadania ({status}). {error or ''}".strip(),
            )
        return result[:MAX_RESULT] or "Sub-agent zakończył pracę bez tekstu wyniku."

    return {
        DELEGATE: mcp_gateway.BuiltinTool(
            name=DELEGATE,
            description=(
                "Zleć zadanie swojemu sub-agentowi i poczekaj na wynik. Sub-agent nie widzi Twojej rozmowy, "
                "więc opisz zadanie w całości."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "agent": {"type": "string", "description": "Nazwa sub-agenta"},
                    "task": {"type": "string", "description": "Pełny opis zadania"},
                },
                "required": ["agent", "task"],
            },
            handler=delegate_tool,
            read_only=False,
        ),
        LIST: mcp_gateway.BuiltinTool(
            name=LIST,
            description="Lista Twoich sub-agentów z rolami i wskazówkami, kiedy im zlecać.",
            input_schema={"type": "object", "properties": {}},
            handler=list_tool,
        ),
    }


async def _parent(s: AsyncSession, grant: mcp_gateway.Grant) -> AgentRun:
    run = await s.get(AgentRun, grant.run_id) if grant.run_id else None
    if run is None:
        raise DomainError(
            "runs.delegate_no_run", "Delegacja działa tylko w trakcie przebiegu agenta."
        )
    return run
