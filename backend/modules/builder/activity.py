# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „processes”: dziennik zadań AI w rozmowie. Superagent pokazuje, co AI robiła i z jakim skutkiem
(przebiegi agentów oraz krótkie wywołania: pomoc przy tekście, dane przygotowane w procesie). Tylko odczyt."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import identity, mcp_gateway, runtime, translations
from modules.builder.helpers import actor_for

ACTIVITY_TOOLS = ("builder_list_ai_activity", "builder_token_limits", "builder_ui_languages")
PERMISSION = identity.Permission.PROCESS_RUN
KINDS = (
    "process",
    "chat",
    "repair",
    "delegation",
    "agent",
    "text_assist",
    "process_ai",
    "designer",
)


def activity_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_activity(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        limit = max(1, min(int(args.get("limit") or 20), 50))
        kind = str(args.get("kind") or "")
        status = str(args.get("status") or "")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            admin = identity.access.is_admin(actor)
            runs = (
                select(runtime.AgentRun).order_by(runtime.AgentRun.created_at.desc()).limit(limit)
            )
            calls = select(runtime.AiCall).order_by(runtime.AiCall.created_at.desc()).limit(limit)
            if kind:
                runs = runs.where(runtime.AgentRun.kind == kind)
                calls = calls.where(runtime.AiCall.kind == kind)
            if status:
                runs = runs.where(runtime.AgentRun.status == status)
                calls = calls.where(runtime.AiCall.status == status)
            if not admin:
                runs = runs.where(runtime.AgentRun.owner_id == actor.user_id)
                calls = calls.where(runtime.AiCall.owner_id == actor.user_id)
            items = [
                {
                    "kind": r.kind,
                    "status": r.status,
                    "agent_id": r.agent_id,
                    "runtime": r.runtime,
                    "model": r.model,
                    "at": r.created_at.isoformat(),
                    "error": (r.error or "")[:200] or None,
                    "link": f"/runs/{r.context_ref}" if r.context_ref else f"/agents/{r.agent_id}",
                }
                for r in await s.scalars(runs)
            ] + [
                {
                    "kind": c.kind,
                    "status": c.status,
                    "runtime": c.runtime,
                    "model": c.model,
                    "at": c.created_at.isoformat(),
                    "duration_ms": c.duration_ms,
                    "link": f"/runs/{c.context_ref}" if c.context_ref else None,
                }
                for c in await s.scalars(calls)
            ]
        items.sort(key=lambda x: str(x["at"]), reverse=True)
        return {"items": items[:limit], "view": "/log"}

    async def token_limits(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)

            # klucze bez słowa „token”: redakcja sekretów zamaskowałaby wartości
            def plain(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
                return [
                    {
                        "runtime": r["runtime"],
                        "period": r["period"],
                        "limit": r["max_tokens"],
                        "used": r["used"],
                        "remaining": r["remaining"],
                    }
                    for r in rows
                ]

            mine = plain(await runtime.limits.status_for(s, scope="user", user_id=actor.user_id))
            out: dict[str, Any] = {
                "enabled": await runtime.limits.enabled(s),
                "mine": mine,
                "view": "/account/settings",
            }
            if identity.access.is_admin(actor):
                out["system"] = plain(
                    await runtime.limits.status_for(s, scope="system", user_id=None)
                )
                out["admin_view"] = "/settings"
        return out

    async def ui_languages(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            data = await translations.snapshot(s)
            await s.commit()  # pierwszy odczyt dosiewa języki wbudowane
            ref = str(args.get("field_ref") or "").strip()
            field = await translations.field_values(s, ref) if ref else None
        return {
            **({"field_ref": ref, "field_values": field} if field is not None else {}),
            "languages": [
                {"code": x["code"], "name": x["name"], "main": x["slot"] is not None}
                for x in data["languages"]
            ],
            "edited_texts": {code: len(v) for code, v in data["overrides"].items()},
            "admin_view": "/settings?tab=languages",
        }

    return {
        "builder_ui_languages": mcp_gateway.BuiltinTool(
            name="builder_ui_languages",
            description=(
                "Języki interfejsu (tylko odczyt): lista języków z oznaczeniem dwóch głównych, między którymi "
                "użytkownicy się przełączają, i liczba tekstów poprawionych w aplikacji w każdym języku. "
                "Języki i teksty edytuje administrator w Ustawieniach, zakładka Języki (/settings?tab=languages): "
                "dodaje język, usuwa każdy poza polskim i angielskim, a teksty wpisuje obok języka wzorcowego. "
                "Z field_ref (np. agent:<id>:name, process:<id>:description, service:<id>:name, "
                "process:<id>:in:f:<klucz pola>:label dla parametrów procesu, "
                "process:<id>:step:<krok>:f:<klucz pola>:label dla formularza kroku, "
                "trigger:<id>:f:<klucz pola>:label dla formularza publicznego) zwraca też wartości tego pola "
                "w innych językach, które autor wpisuje lub tłumaczy automatycznie ikoną języków przy polu."
            ),
            input_schema={"type": "object", "properties": {"field_ref": {"type": "string"}}},
            handler=ui_languages,
            read_only=True,
        ),
        "builder_token_limits": mcp_gateway.BuiltinTool(
            name="builder_token_limits",
            description=(
                "Limity tokenów (tylko odczyt): limity obowiązujące osobę rozmawiającą z agentem wraz ze zużyciem "
                "w bieżącym dniu i miesiącu, czy limity są włączone, a dla administratora także limity agentów "
                "systemowych. Po przekroczeniu start uruchomienia jest odrzucany. Limity ustawia administrator "
                "w Ustawieniach, zakładka CLI."
            ),
            input_schema={"type": "object", "properties": {}},
            handler=token_limits,
            read_only=True,
        ),
        "builder_list_ai_activity": mcp_gateway.BuiltinTool(
            name="builder_list_ai_activity",
            description=(
                "Dziennik zadań AI (ekran Dziennik na żywo): ostatnie przebiegi agentów i krótkie wywołania AI, "
                "najnowsze pierwsze. Filtry: kind (process, chat, repair, delegation, agent, text_assist, "
                "process_ai, designer), status (succeeded, failed, cancelled, timeout), limit do 50."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "status": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
            handler=list_activity,
            read_only=True,
        ),
    }
