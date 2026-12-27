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
FORK = "fork_self"
FORK_RUNTIME = "claude-cli"
FORK_PROMPT = (
    "Jesteś teraz kopią tego agenta, utworzoną narzędziem `fork_self`. Znasz całą rozmowę do tej chwili. Nie "
    "prowadź dalej całego zadania i nie czekaj na wynik `fork_self`: resztę robi oryginał i inne kopie. Wykonaj "
    "wyłącznie poniższą część i odpowiedz samym wynikiem, bo tylko Twoja ostatnia odpowiedź do niego wróci.\n\n"
    "Twoja część: "
)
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


async def _may_fork(s: AsyncSession, run: AgentRun) -> bool:
    if not await settings.get_value(s, settings.FORK_ENABLED):
        return False
    spec = await agents.get_version(s, run.agent_id, run.agent_version)
    return spec.runtime == FORK_RUNTIME


async def fork_tools_for_run(s: AsyncSession, run: AgentRun) -> list[str]:
    """Kopia dostaje tę samą listę (wspólny początek w pamięci podręcznej), a odmawia jej samo narzędzie."""
    return [FORK] if await _may_fork(s, run) else []


async def fork_hint(s: AsyncSession, spec: agents.AgentSpec, run_id: str) -> str:
    run = await s.get(AgentRun, run_id)
    if run is None or not await _may_fork(s, run):
        return ""
    return (
        "\n\n# Praca równoległa\nGdy zadanie dzieli się na niezależne części, rozdaj je narzędziem `fork_self`: "
        "każda część trafia do Twojej kopii, która zna całą rozmowę, więc wystarczy krótko napisać, którą część "
        "ma zrobić. Kopie pracują naraz w tym samym katalogu, więc nie zlecaj im zmian w tych samych plikach. "
        "Drobiazgi i kroki zależne od siebie rób sam, tak samo wywołania, których wynik ma zostać zapisany "
        "w procesie."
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

    async def fork_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        tasks = [str(t).strip() for t in args.get("tasks") or [] if str(t).strip()]
        if not tasks:
            raise DomainError("runs.fork_empty", "Podaj listę części do zrobienia (pole `tasks`).")
        return await _fork(manager, grant, tasks)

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
        FORK: mcp_gateway.BuiltinTool(
            name=FORK,
            description=(
                "Rozdziel niezależne części pracy między swoje kopie, które działają równolegle, i poczekaj na "
                "wszystkie wyniki. Każda kopia zna całą Twoją rozmowę, więc opisz tylko jej część."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "tasks": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "description": "Po jednym opisie części dla każdej kopii",
                    }
                },
                "required": ["tasks"],
            },
            handler=fork_tool,
            read_only=False,
        ),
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


async def _free_slots(s: AsyncSession, owner_id: str) -> tuple[int, int]:
    """Ile sub-agentów i kopii właściciela może jeszcze wystartować (limit równy puli) i sam limit."""
    busy = await s.scalar(
        select(func.count())
        .select_from(AgentRun)
        .where(
            AgentRun.owner_id == owner_id,
            AgentRun.kind == "delegation",
            AgentRun.status.in_(ACTIVE),
        )
    )
    limit = int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS))
    return limit - int(busy or 0), limit


async def _fork(manager: RunManager, grant: mcp_gateway.Grant, tasks: list[str]) -> str:
    """Kopie startują falami, tyle naraz, na ile pozwala limit. Wyniki wracają razem, w kolejności części."""
    sessionmaker = manager.sessionmaker
    async with sessionmaker() as s:
        parent = await _parent(s, grant)
        if parent.forked_from:
            raise DomainError(
                "runs.fork_nested", "Jesteś już kopią. Nie rozdzielaj dalej, zrób swoją część sam."
            )
        if not await _may_fork(s, parent):
            raise DomainError("runs.fork_disabled", "Praca równoległa kopii agenta jest wyłączona.")
        max_depth = int(await settings.get_value(s, settings.MAX_DELEGATION_DEPTH))
        max_count = int(await settings.get_value(s, settings.MAX_DELEGATIONS))
        if parent.depth + 1 > max_depth:
            raise DomainError(
                "runs.delegate_depth",
                f"Przekroczono maksymalną głębokość delegacji ({max_depth}). Wykonaj to zadanie sam.",
            )
        used = await s.scalar(
            select(func.count()).select_from(AgentRun).where(AgentRun.parent_run_id == parent.id)
        )
        if (used or 0) + len(tasks) > max_count:
            raise DomainError(
                "runs.delegate_limit",
                f"Limit zleceń w jednym przebiegu to {max_count}, a zostało {max(max_count - (used or 0), 0)}. "
                "Połącz części albo wykonaj resztę sam.",
            )
        parent_id, owner_id, agent_id = parent.id, parent.owner_id, parent.agent_id
        agent = await agents.get(s, agent_id)
        name = agent.name

    pending = list(enumerate(tasks))
    running: dict[asyncio.Task[None], tuple[int, str, dict[str, Any]]] = {}
    outcomes: dict[int, dict[str, Any]] = {}
    refused = ""

    while pending or running:
        async with _start_lock:
            if pending and await manager.stopping(parent_id):
                pending, refused = [], "Przebieg został przerwany."
            async with sessionmaker() as s:
                free, limit = await _free_slots(s, owner_id)
            if pending and free <= 0 and not running:
                pending, refused = [], f"Pracuje już za dużo sub-agentów (limit {limit})."
            while pending and free > 0:
                index, task = pending.pop(0)
                child = await manager.start(
                    agent_id=agent_id,
                    prompt=FORK_PROMPT + task[:MAX_TASK],
                    owner_id=owner_id,
                    parent_run_id=parent_id,
                    delegation_task=task[:MAX_TASK],
                    fork=True,
                )
                base = {
                    "child_run_id": child.id,
                    "agent_id": agent_id,
                    "agent_name": name,
                    "task": redact_message(task, limit=2000),
                    "fork": True,
                }
                await manager.emit(parent_id, EVENT, {**base, "status": "running"})
                running[asyncio.create_task(manager.wait(child.id))] = (index, child.id, base)
                free -= 1
        if not running:
            break
        done_tasks, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
        for finished in done_tasks:
            index, child_id, base = running.pop(finished)
            async with sessionmaker() as s:
                done = await manager.get(s, child_id)
                outcome = {
                    "status": done.status,
                    "result": done.result_text or "",
                    "error": done.error,
                }
                cost, turns = done.cost_usd, done.num_turns
            outcomes[index] = outcome
            await manager.emit(
                parent_id,
                EVENT,
                {
                    **base,
                    "status": outcome["status"],
                    "cost_usd": cost,
                    "num_turns": turns,
                    "result": redact_message(outcome["result"], limit=2000),
                    "error": outcome["error"],
                },
            )

    share = MAX_RESULT // len(tasks)
    parts, ok = [], 0
    for index, task in enumerate(tasks):
        head = f"## Część {index + 1}: {task[:200]}"
        found = outcomes.get(index)
        if found is None:
            parts.append(f"{head}\nNIE WYKONANA. {refused}".strip())
        elif found["status"] != "succeeded":
            parts.append(f"{head}\nBŁĄD ({found['status']}): {found['error'] or ''}".strip())
        else:
            ok += 1
            text = found["result"] or "Kopia zakończyła pracę bez tekstu wyniku."
            if len(text) > share:
                text = f"{text[:share]}\n…(ucięto: pokazano {share} z {len(text)} znaków)"
            parts.append(f"{head}\n{text}")
    if not ok:
        raise DomainError(
            "runs.fork_failed", "Żadna kopia nie wykonała zadania.\n" + "\n".join(parts)
        )
    return "\n\n".join(parts)


async def _parent(s: AsyncSession, grant: mcp_gateway.Grant) -> AgentRun:
    run = await s.get(AgentRun, grant.run_id) if grant.run_id else None
    if run is None:
        raise DomainError(
            "runs.delegate_no_run", "Delegacja działa tylko w trakcie przebiegu agenta."
        )
    return run
