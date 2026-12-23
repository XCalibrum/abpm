# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „processes”: przebieg procesu w rozmowie (stan, kroki, gałęzie) i jego wznowienie od wybranego kroku
z punktem zatrzymania. Te same uprawnienia i walidacje co przyciski w widoku przebiegu."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import engine, identity, mcp_gateway
from modules.builder.helpers import actor_for

RUN_TOOLS = ("builder_get_run", "builder_resume_run")
PERMISSION = identity.Permission.PROCESS_RUN

_ERROR = 300


async def _view(s: AsyncSession, run: engine.ProcessRun) -> dict[str, Any]:
    out = await engine.detail(s, run)
    return {
        "id": out["id"],
        "name": out["name"],
        "status": out["status"],
        "current_step": out["current_step"],
        "error": (out["error"] or "")[:_ERROR] or None,
        "waiting_lock": out["waiting_lock"],
        "rolled_back": out["rolled_back"],
        "steps": [
            {"step_id": x["step_id"], "title": x["title"], "status": x["status"]}
            for x in out["steps"]
            if not x["voided"]
        ],
        "branches": [
            {
                "id": b["id"],
                "name": b["branch_name"],
                "fork_step": b["fork_step"],
                "status": b["status"],
                "current_step": b["current_step"],
                "error": (b["error"] or "")[:_ERROR] or None,
            }
            for b in out["branches"]
        ],
        "link": f"/runs/{out['id']}",
    }


def run_tools(
    sessionmaker: async_sessionmaker[AsyncSession], runner: engine.Engine | None
) -> dict[str, mcp_gateway.BuiltinTool]:
    if runner is None:
        return {}

    async def get_run(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            run = await runner.get(s, str(args.get("run_id") or ""))
            await engine.visibility.ensure(s, actor, run)
            return await _view(s, run)

    async def resume_run(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        run_id = str(args.get("run_id") or "")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await engine.visibility.ensure(s, actor, await runner.get(s, run_id), edit=True)
            run = await runner.resume_run(
                s,
                actor,
                run_id,
                note=str(args.get("note") or "")[:2000],
                from_step=str(args.get("from_step") or "") or None,
                stop_at=str(args.get("stop_at") or "") or None,
            )
            return await _view(s, run)

    run_id = {"type": "string", "description": "id przebiegu procesu"}
    return {
        "builder_get_run": mcp_gateway.BuiltinTool(
            name="builder_get_run",
            description=(
                "Stan przebiegu procesu: status (paused = zatrzymany przed krokiem), wykonane kroki, gałęzie "
                "rozgałęzienia (każda to osobny przebieg z własnym id), czekanie na zablokowany rekord i liczba "
                "cofniętych zapisów."
            ),
            input_schema={
                "type": "object",
                "properties": {"run_id": run_id},
                "required": ["run_id"],
            },
            handler=get_run,
            read_only=True,
        ),
        "builder_resume_run": mcp_gateway.BuiltinTool(
            name="builder_resume_run",
            description=(
                "Wznawia przebieg w imieniu użytkownika, tylko na jego wyraźne polecenie. Bez from_step: od kroku, "
                "na którym stanął, a zatrzymany (paused) idzie dalej. from_step: od wybranego kroku, także po sukcesie, "
                "wyniki dalszych kroków są unieważniane, a utworzone rekordy aktualizowane zamiast tworzone drugi raz. "
                "stop_at: krok, przed którym przebieg się zatrzyma."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "run_id": run_id,
                    "from_step": {"type": "string", "description": "id kroku z definicji procesu"},
                    "stop_at": {"type": "string", "description": "id kroku z definicji procesu"},
                    "note": {"type": "string", "description": "wskazówka dla ponowionego kroku"},
                },
                "required": ["run_id"],
            },
            handler=resume_run,
        ),
    }
