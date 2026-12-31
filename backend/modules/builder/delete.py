# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia usuwania trybu przewodnika: tylko elementy z rejestru rozmowy, bez kaskady."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import (
    agents,
    form_library,
    identity,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    sources,
    triggers,
)
from modules.builder import session
from modules.builder.dependents import ensure_unused
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for
from modules.builder.hold_guard import ensure_operation
from modules.builder.targets import describer

DELETE_TOOLS = (
    "builder_delete_service",
    "builder_delete_operation",
    "builder_delete_skill",
    "builder_delete_knowledge",
    "builder_delete_agent",
    "builder_delete_process",
    "builder_delete_object",
    "builder_delete_record",
    "builder_delete_view",
    "builder_delete_page",
    "builder_delete_form_template",
    "builder_delete_trigger",
    "builder_delete_knowledge_relation",
)

P = identity.Permission
Work = Callable[[AsyncSession, identity.Principal], Awaitable[None]]


def _str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", f"Podaj „{key}” (tekst).")
    return value


def delete_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    def _link(kind: str, item_id: str) -> str:
        try:
            return link_for(kind, item_id)
        except KeyError:
            return ""

    async def remove(
        grant: mcp_gateway.Grant,
        permission: identity.Permission,
        kind: str,
        item_id: str,
        work: Work,
        *,
        action: str = "delete",
        mark: bool = True,
        use_check: str | None = None,
        out_type: str | None = None,
    ) -> dict[str, Any]:
        """Uprawnienie, rejestr rozmowy, zależności, usunięcie, audyt, ``deleted_at``, commit.

        ``kind`` i ``item_id`` wskazują wpis w rejestrze rozmowy (rekord: typ ``record``).
        """
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, permission)
            if await session.conversation_of(s, grant) is None:
                raise DomainError(
                    "builder.no_session",
                    "Usuwanie działa tylko w rozmowie z agentem w trybie przewodnika.",
                )
            await session.require_owned(s, grant, kind, item_id, _link(kind, item_id))
            await ensure_quota(s, grant)
            try:
                if use_check:
                    await ensure_unused(s, use_check, item_id)
                await work(s, actor)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, f"builder.{kind}.{action}", kind, item_id)
            if mark:
                await session.mark_deleted(s, grant, kind, item_id)
            await s.commit()
            return {"deleted": True, "type": out_type or kind, "id": item_id}

    async def delete_service(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            identity.access.ensure_edit(actor, await services.get(s, item_id), "usługa")
            await services.delete_service(s, item_id, actor)

        return await remove(grant, P.SERVICE_MANAGE, "service", item_id, work, use_check="service")

    async def delete_operation(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc_id, name = _str(args, "service_id"), _str(args, "name")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            svc = await services.get(s, svc_id)
            identity.access.ensure_edit(actor, svc, "usługa")
            if (current := services.operations_of(svc).get(name)) is not None:
                ensure_operation(current, None)
            await services.delete_operation(s, svc_id, actor, name)

        return await remove(
            grant,
            P.SERVICE_MANAGE,
            "service",
            svc_id,
            work,
            action="operation_delete",
            mark=False,
            out_type="operation",
        )

    async def delete_skill(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await agents.skill_for(s, actor, item_id, edit=True)
            await agents.delete_skill(s, actor, item_id)

        return await remove(grant, P.SKILL_MANAGE, "skill", item_id, work)

    async def delete_knowledge(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await agents.knowledge_for(s, actor, item_id, edit=True)
            await agents.delete_knowledge(s, actor, item_id)

        return await remove(grant, P.SKILL_MANAGE, "knowledge", item_id, work)

    async def delete_knowledge_relation(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id, relation_id = _str(args, "id"), _str(args, "relation_id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            knowledge = await agents.knowledge_for(s, actor, item_id)
            viewer = await sources.viewer_of(s, actor.user_id)
            scope = sources.relations.scope_of(knowledge)
            found = await sources.relations.get(s, scope, viewer, relation_id)
            await sources.relations.remove(s, actor, found)

        return await remove(
            grant,
            P.SKILL_MANAGE,
            "knowledge",
            item_id,
            work,
            action="relation_delete",
            mark=False,
            out_type="relation",
        )

    async def delete_agent(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await agents.get_for(s, actor, item_id, edit=True)
            await agents.delete_agent(s, actor, item_id)

        return await remove(grant, P.AGENT_MANAGE, "agent", item_id, work, use_check="agent")

    async def delete_process(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await processes.get_for(s, actor, item_id, edit=True)
            await processes.delete_process(s, actor, item_id)

        return await remove(grant, P.PROCESS_MANAGE, "process", item_id, work, use_check="process")

    async def delete_object(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await objects.delete(s, actor, item_id)

        return await remove(grant, P.OBJECT_MANAGE, "object", item_id, work, use_check="object")

    async def delete_record(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id, record_id = _str(args, "id"), _str(args, "record_id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await objects.access.load(s, actor, object_id)
            obj = await objects.get_live(s, object_id)
            await objects.records.delete_record(s, obj, record_id, actor_id=actor.user_id)

        return await remove(grant, P.RECORD_MANAGE, "record", record_id, work)

    async def delete_view(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id, view_id = _str(args, "id"), _str(args, "view_id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await objects.views.delete_view(s, actor, object_id, view_id)

        return await remove(
            grant,
            P.OBJECT_MANAGE,
            "object",
            object_id,
            work,
            action="view_delete",
            mark=False,
            out_type="view",
        )

    async def delete_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await pages.delete(s, actor, item_id)

        return await remove(grant, P.OBJECT_MANAGE, "page", item_id, work, use_check="page")

    async def delete_form_template(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            await form_library.delete(s, actor, item_id)

        return await remove(grant, P.PROCESS_MANAGE, "form_template", item_id, work)

    async def delete_trigger(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        item_id = _str(args, "id")

        async def work(s: AsyncSession, actor: identity.Principal) -> None:
            svc = await triggers.get(s, item_id)
            identity.access.ensure_edit(actor, svc, "usługa wyzwalająca")
            # bez ``actor``: usługi „Strona” agent nie usuwa (link i urządzenia prowadzi człowiek)
            await triggers.delete_service(s, item_id)

        return await remove(grant, P.TRIGGER_MANAGE, "trigger", item_id, work, use_check="trigger")

    text = {"type": "string"}

    def tool(name: str, description: str, props: dict[str, Any], handler: Any) -> Any:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema={"type": "object", "properties": props, "required": list(props)},
            handler=handler,
            read_only=False,
            destructive=True,
            describe=describer(sessionmaker, name),
        )

    rule = (
        " Tylko element utworzony w tej rozmowie. Odmawia, gdy coś go używa (zwraca listę), "
        "więc usuwaj od elementów zależnych. Po przeczytaniu danych spoza firmy nic nie znika od razu: powstaje "
        "prośba do decyzji człowieka, której nie ponawiasz."
    )
    return {
        t.name: t
        for t in (
            tool("builder_delete_service", "Usuwa usługę." + rule, {"id": text}, delete_service),
            tool(
                "builder_delete_operation",
                "Usuwa operację z usługi utworzonej w tej rozmowie.",
                {"service_id": text, "name": text},
                delete_operation,
            ),
            tool("builder_delete_skill", "Usuwa skill." + rule, {"id": text}, delete_skill),
            tool(
                "builder_delete_knowledge",
                "Usuwa źródło wiedzy." + rule,
                {"id": text},
                delete_knowledge,
            ),
            tool(
                "builder_delete_knowledge_relation",
                "Usuwa powiązanie (id źródła wiedzy i relation_id) ze źródła utworzonego w tej rozmowie.",
                {"id": text, "relation_id": text},
                delete_knowledge_relation,
            ),
            tool("builder_delete_agent", "Usuwa agenta." + rule, {"id": text}, delete_agent),
            tool("builder_delete_process", "Usuwa proces." + rule, {"id": text}, delete_process),
            tool("builder_delete_object", "Usuwa obiekt." + rule, {"id": text}, delete_object),
            tool(
                "builder_delete_record",
                "Usuwa rekord obiektu (id obiektu i record_id). Tylko rekord utworzony w tej rozmowie.",
                {"id": text, "record_id": text},
                delete_record,
            ),
            tool(
                "builder_delete_view",
                "Usuwa widok listy (id obiektu i view_id) obiektu utworzonego w tej rozmowie.",
                {"id": text, "view_id": text},
                delete_view,
            ),
            tool("builder_delete_page", "Usuwa stronę." + rule, {"id": text}, delete_page),
            tool(
                "builder_delete_form_template",
                "Usuwa szablon formularza." + rule,
                {"id": text},
                delete_form_template,
            ),
            tool(
                "builder_delete_trigger",
                "Usuwa usługę wyzwalającą razem z jej zdarzeniami. Odmawia, gdy proces startuje z jej zdarzenia."
                + rule,
                {"id": text},
                delete_trigger,
            ),
        )
    }
