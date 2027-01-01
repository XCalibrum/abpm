# SPDX-License-Identifier: LicenseRef-ABPM
"""B1 — narzędzia odczytu Budowniczego (``builder_list_*``, ``builder_get_*``): bez sekretów, strony ≤ 50."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.redaction import redact
from modules import agents, credentials, identity, local_commands, mcp_gateway, processes, services
from modules.builder import seen
from modules.builder.helpers import actor_for

MAX_LIMIT = 50

#: zakres → narzędzia odczytu dostępne po jego włączeniu
READ_TOOLS: dict[str, tuple[str, ...]] = {
    "services": ("builder_list_credentials", "builder_list_services", "builder_get_service"),
    "skills": ("builder_list_skills", "builder_get_skill", "builder_list_local_commands"),
    "agents": ("builder_list_agents", "builder_get_agent"),
    "processes": (
        "builder_list_processes",
        "builder_get_process",
        "builder_list_process_versions",
        "builder_list_groups",
    ),
}

_PAGE = {
    "q": {"type": "string", "description": "fragment nazwy"},
    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
    "offset": {"type": "integer", "minimum": 0},
}
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_AGENT_FILTERS = {
    "model": {"type": "string", "description": "model agenta, @default = domyślny z Ustawień"},
    "effort": {"type": "string", "description": "@default, low, medium, high, xhigh, max"},
    "skill_id": {"type": "string", "description": "id skilla, który ma agent"},
    "has_sub_agents": {"type": "boolean"},
}
_PROCESS_FILTERS = {
    "trigger": {"type": "string", "description": "manual, form, event, object, process"},
    "human_tasks": {"type": "boolean", "description": "krok manualny, podgląd albo akceptacja"},
    "published": {"type": "boolean"},
    "startable": {"type": "boolean", "description": "tylko do ręcznego uruchomienia teraz"},
    "agent_id": {"type": "string", "description": "id agenta, który pracuje w procesie"},
}


def _with_filters(extra: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": {**_PAGE, **extra}}


def _flag(args: dict[str, Any], key: str) -> bool | None:
    value = args.get(key)
    if value is None or isinstance(value, bool):
        return value
    raise DomainError("builder.bad_args", f"{key} musi być prawdą albo fałszem.")


def _page(args: dict[str, Any]) -> tuple[str, int, int]:
    try:
        limit = int(args.get("limit", 20))
        offset = int(args.get("offset", 0))
    except (TypeError, ValueError):
        raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
    return str(args.get("q", "")), max(1, min(limit, MAX_LIMIT)), max(0, offset)


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id zasobu (tekst).")
    return value


def _listing(items: list[dict[str, Any]], total: int, offset: int) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }


def read_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def run(grant: mcp_gateway.Grant, permission: identity.Permission, work: Any) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, permission)
            return redact(await work(s, actor))

    async def list_credentials(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            rows, total = await credentials.search(s, q=q, limit=limit, offset=offset, actor=actor)
            items = [{"id": c.id, "name": c.name, "kind": c.kind} for c in rows]
            return _listing(items, total, offset)

        return await run(grant, identity.Permission.SERVICE_MANAGE, work)

    async def list_services(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            rows, total = await services.search(s, q=q, limit=limit, offset=offset, actor=actor)
            items = [
                {k: d[k] for k in ("id", "name", "base_url", "operation_count")}
                | {"auth_id": d["credential_id"]}
                for d in (services.to_dict(r) for r in rows)
            ]
            return _listing(items, total, offset)

        return await run(grant, identity.Permission.SERVICE_MANAGE, work)

    async def get_service(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc_id = _id(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            svc = await services.get(s, svc_id)
            identity.access.ensure_view(actor, svc, "usługa")
            full = services.to_dict(svc, with_operations=True)
            # klucz „credential_*” maskuje redakcja — id poświadczenia podajemy jako auth_id
            out = {k: full[k] for k in ("id", "name", "base_url", "format")}
            out["auth_id"] = full["credential_id"]
            out["operations"] = [
                {
                    k: op[k]
                    for k in (
                        "name",
                        "title",
                        "method",
                        "path",
                        "read_only",
                        "enabled",
                        "input_schema",
                    )
                }
                | ({"protocol": op["protocol"], "query": op["query"]} if op.get("query") else {})
                for op in full["operations"]
            ]
            return out

        return await run(grant, identity.Permission.SERVICE_MANAGE, work)

    async def list_skills(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            rows, total = await agents.list_skills(
                s, actor, limit=limit, offset=offset, **({"q": q} if q else {})
            )
            return _listing([{"id": r.id, "name": r.name} for r in rows], total, offset)

        return await run(grant, identity.Permission.SKILL_MANAGE, work)

    async def list_local_commands(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            # bez programu, argumentów i środowiska: definiuje je tylko administrator w Ustawieniach
            rows = [
                {
                    "skill_entry": local_commands.skill_ref(c.id),
                    "name": c.name,
                    "description": c.description,
                    "params": [p.name for p in c.params],
                }
                for c in await local_commands.list_commands(s, only_enabled=True)
                if q.lower() in c.name.lower() or q.lower() in c.id
            ]
            return _listing(rows[offset : offset + limit], len(rows), offset)

        return await run(grant, identity.Permission.SKILL_MANAGE, work)

    async def get_skill(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        skill_id = _id(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            skill = await agents.skill_for(s, actor, skill_id)
            return {"id": skill.id, **agents.as_skill_in(skill).model_dump()}

        return await run(grant, identity.Permission.SKILL_MANAGE, work)

    async def list_agents(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            rows = await agents.list_agents(s, actor, **({"q": q} if q else {}))
            flt = agents.AgentFilters(
                model=str(args.get("model") or ""),
                effort=str(args.get("effort") or ""),
                skill=str(args.get("skill_id") or ""),
                sub_agents=_flag(args, "has_sub_agents"),
            )
            rows = [a for a in rows if flt.matches(a)]
            page = rows[offset : offset + limit]
            items = [
                {k: d[k] for k in ("id", "name", "role", "model", "version")}
                for d in (agents.summary(a) for a in page)
            ]
            return _listing(items, len(rows), offset)

        return await run(grant, identity.Permission.AGENT_MANAGE, work)

    async def get_agent(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        agent_id = _id(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            agent = await agents.get_for(s, actor, agent_id)
            spec = agents.AgentSpec.model_validate(agent.spec)
            return {"id": agent.id, "version": agent.version, "spec": spec.model_dump()}

        return await run(grant, identity.Permission.AGENT_MANAGE, work)

    async def list_processes(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            rows = await processes.list_processes(s, actor, **({"q": q} if q else {}))
            flt = processes.ProcessFilters(
                trigger=str(args.get("trigger") or ""),
                human_tasks=_flag(args, "human_tasks"),
                published=_flag(args, "published"),
                agent_id=str(args.get("agent_id") or ""),
            )
            rows = [p for p in rows if flt.matches(p)]
            if _flag(args, "startable"):
                ready = await processes.startable_ids(s, [p.id for p in rows])
                rows = [p for p in rows if p.id in ready]
            page = rows[offset : offset + limit]
            items = []
            for p in page:
                d = await processes.summary(s, p)
                items.append(
                    {
                        k: d[k]
                        for k in (
                            "id",
                            "name",
                            "ready",
                            "step_count",
                            "trigger_kind",
                            "human_tasks",
                            "published_version",
                            "has_unpublished_changes",
                        )
                    }
                )
            return _listing(items, len(rows), offset)

        return await run(grant, identity.Permission.PROCESS_MANAGE, work)

    async def get_process(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        process_id = _id(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            process = await processes.get_for(s, actor, process_id)
            d = await processes.detail(s, process)
            seen.remember(grant, process.id, d["revision"])
            return {
                k: d[k]
                for k in (
                    "id",
                    "revision",
                    "published_version",
                    "has_unpublished_changes",
                    "ready",
                    "issues",
                    "spec",
                )
            }

        return await run(grant, identity.Permission.PROCESS_MANAGE, work)

    async def list_process_versions(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        process_id = _id(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            process = await processes.get_for(s, actor, process_id)
            rows = await processes.list_versions(s, process.id)
            return {
                "published_version": process.published_version,
                "items": [
                    {"version": v.version, "note": v.note, "created_at": v.created_at.isoformat()}
                    for v in rows[:MAX_LIMIT]
                ],
            }

        return await run(grant, identity.Permission.PROCESS_MANAGE, work)

    async def list_groups(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q, limit, offset = _page(args)

        async def work(s: AsyncSession, actor: identity.Principal) -> Any:
            found = await identity.groups.find(s, q, limit, offset)
            return _listing(found["items"], found["total"], offset)

        return await run(grant, identity.Permission.PROCESS_MANAGE, work)

    def tool(
        name: str, description: str, schema: dict[str, Any], handler: Any
    ) -> mcp_gateway.BuiltinTool:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema=schema,
            handler=handler,
            read_only=True,
        )

    page = {"type": "object", "properties": _PAGE}
    return {
        t.name: t
        for t in (
            tool(
                "builder_list_credentials",
                "Lista poświadczeń (id, nazwa, typ), bez wartości. Wskazuj je po id.",
                page,
                list_credentials,
            ),
            tool(
                "builder_list_services",
                "Lista usług REST z liczbą operacji. Pole auth_id to id podpiętego poświadczenia.",
                page,
                list_services,
            ),
            tool(
                "builder_get_service",
                "Usługa z operacjami (nazwa, metoda, ścieżka, schemat wejścia).",
                _ID,
                get_service,
            ),
            tool("builder_list_skills", "Lista skilli z biblioteki.", page, list_skills),
            tool("builder_get_skill", "Skill: instrukcje, narzędzia, serwery MCP.", _ID, get_skill),
            tool(
                "builder_list_local_commands",
                "Komendy lokalne zdefiniowane przez administratora. Wpis skill_entry (cmd:<id>) dodaje do skilla tylko "
                "administrator w UI. Komend nie da się tworzyć, zmieniać ani podpinać narzędziami Budowniczego.",
                page,
                list_local_commands,
            ),
            tool(
                "builder_list_agents",
                "Lista agentów widocznych dla użytkownika. Filtry jak na ekranie Agenci: model, wysiłek, skill, "
                "sub-agenci. Model, wysiłek i skill przyjmują kilka wartości: „a|b”.",
                _with_filters(_AGENT_FILTERS),
                list_agents,
            ),
            tool("builder_get_agent", "Pełna specyfikacja agenta.", _ID, get_agent),
            tool(
                "builder_list_processes",
                "Lista procesów (ready = gotowy do uruchomienia). Filtry jak na ekranie Procesy: element startowy, "
                "zadania dla ludzi, opublikowany, agent. Element startowy i agent przyjmują kilka wartości: „a|b”. "
                "startable=true: tylko te, które można teraz uruchomić ręcznie.",
                _with_filters(_PROCESS_FILTERS),
                list_processes,
            ),
            tool(
                "builder_get_process",
                "Szkic procesu (spec), uwagi grafu i numer wersji opublikowanej.",
                _ID,
                get_process,
            ),
            tool(
                "builder_list_process_versions",
                "Opublikowane wersje procesu (numer, notatka, data).",
                _ID,
                list_process_versions,
            ),
            tool(
                "builder_list_groups",
                "Grupy użytkowników (id, nazwa, liczba osób) do przydziału zadań w kroku manual albo review "
                "(assignees.group_ids) i do wartości parametru typu group.",
                page,
                list_groups,
            ),
        )
    }


__all__ = ["READ_TOOLS", "read_tools"]
