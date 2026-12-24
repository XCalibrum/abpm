# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: porządek w wynikach zadań osoby, która uruchomiła agenta."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import human, identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain

RESULTS_TOOL = "builder_organize_results"
ACTIONS = ("list", "rename_folder", "move")


def results_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def organize(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        action = str(args.get("action") or "")
        if action not in ACTIONS:
            raise DomainError("builder.bad_args", f"Podaj action: {', '.join(ACTIONS)}.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.PROCESS_MANAGE)
            if action == "list":
                rows, total = await human.service.list_results(
                    s,
                    actor,
                    q=str(args.get("q") or ""),
                    process=str(args.get("process") or ""),
                    limit=30,
                    offset=max(int(args.get("offset") or 0), 0),
                )
                return {
                    "total": total,
                    "items": [
                        {
                            "id": r.id,
                            "title": r.custom_name or r.headline or r.title,
                            "process": r.process_name,
                        }
                        for r in rows
                    ],
                    "process_folders": await human.service.result_folders(s, actor),
                }
            await ensure_quota(s, grant)
            try:
                if action == "rename_folder":
                    process = str(args.get("process") or "")
                    if not process:
                        raise DomainError("builder.bad_args", "Podaj process (nazwa procesu).")
                    await human.service.rename_shelf(
                        s, actor, process, str(args.get("label") or "")
                    )
                    target = process
                else:
                    target = str(args.get("id") or "")
                    path = str(args.get("path") or "")
                    folder = (
                        await identity.folders.ensure_path(s, actor, "results", path)
                        if path
                        else None
                    )
                    await human.service.move_result(
                        s,
                        actor,
                        target,
                        folder_id=folder.id if folder else None,
                        process=str(args.get("process") or "") or None,
                    )
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(s, grant, f"builder.result.{action}", "result", target)
            await s.commit()
            return {"ok": True}

    return mcp_gateway.BuiltinTool(
        name=RESULTS_TOOL,
        description=(
            "Porządek w wynikach zadań użytkownika. action=list (q, process, offset) pokazuje wyniki i foldery "
            "procesów. rename_folder (process, label) zmienia nazwę folderu procesu w wynikach, pusty label "
            "przywraca. move (id) przenosi wynik: path „A/B” do własnego folderu (brakujące powstają), process do "
            "folderu innego procesu, bez obu wraca na miejsce. Proces pochodzenia wyniku się nie zmienia."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": list(ACTIONS)},
                "id": {"type": "string"},
                "q": {"type": "string"},
                "offset": {"type": "integer"},
                "process": {"type": "string"},
                "label": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["action"],
        },
        handler=organize,
    )
