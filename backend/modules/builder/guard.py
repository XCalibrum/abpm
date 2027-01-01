# SPDX-License-Identifier: LicenseRef-ABPM
"""Jedno miejsce rejestru i strażnika własności: owija istniejące narzędzia zapisu Budowniczego.

Tryb przewodnika: tworzenie wpisuje element do rejestru rozmowy, zmiana wymaga wpisu (``builder.not_owned``).
W czacie edytora procesu wolno też zmieniać szkic otwartego procesu (``DRAFT_TOOLS``), nic więcej.
Poza trybem przewodnika narzędzia działają bez zmian.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import mcp_gateway
from modules.builder import folders, page_helper, session
from modules.builder.helpers import link_for

#: narzędzie → (typ w rejestrze, argument z id elementu)
GUARDED: dict[str, tuple[str, str]] = {
    "builder_add_operation": ("service", "service_id"),
    "builder_update_operation": ("service", "service_id"),
    "builder_save_object_interface": ("service", "service_id"),
    "builder_update_skill": ("skill", "id"),
    "builder_update_knowledge": ("knowledge", "id"),
    "builder_add_knowledge_links": ("knowledge", "id"),
    "builder_refresh_knowledge": ("knowledge", "id"),
    "builder_save_knowledge_relation": ("knowledge", "id"),
    "builder_update_agent": ("agent", "id"),
    "builder_set_agent_desktop": ("agent", "id"),
    "builder_update_process": ("process", "id"),
    "builder_edit_process": ("process", "id"),
    "builder_set_process_channels": ("process", "id"),
    "builder_publish_process": ("process", "id"),
    "builder_update_object": ("object", "id"),
    "builder_publish_object": ("object", "id"),
    "builder_set_object_api": ("object", "id"),
    "builder_set_object_source": ("object", "id"),
    "builder_save_view": ("object", "id"),
    "builder_save_related_list": ("object", "id"),
    "builder_save_quick_action": ("object", "id"),
    "builder_save_record_trigger": ("object", "id"),
    "builder_update_page": ("page", "id"),
    "builder_edit_page": ("page", "id"),
    "builder_set_page_style": ("page", "id"),
    "builder_set_trigger_sample": ("trigger", "id"),
    "builder_set_trigger_running": ("trigger", "id"),
    "builder_set_trigger_external": ("trigger", "id"),
    "builder_set_record_interval": ("trigger", "id"),
    "builder_set_guest_source": ("trigger", "id"),
    "builder_publish_page": ("page", "id"),
    "builder_update_form_template": ("form_template", "id"),
    "builder_update_guide": ("guide", "id"),
    "builder_update_role": ("role", "id"),
}

#: zmiany samego szkicu: dozwolone też dla procesu otwartego w edytorze, z którego prowadzona jest rozmowa
DRAFT_TOOLS = frozenset(
    ("builder_update_process", "builder_edit_process", "builder_set_process_channels")
)

#: narzędzie → typ tworzonego elementu (wynik zawiera ``id``)
CREATING: dict[str, str] = {
    "builder_create_service": "service",
    "builder_create_skill": "skill",
    "builder_create_knowledge": "knowledge",
    "builder_create_agent": "agent",
    "builder_create_process": "process",
    "builder_create_object": "object",
    "builder_create_page": "page",
    "builder_create_form_template": "form_template",
    "builder_create_guide": "guide",
    "builder_create_trigger": "trigger",
    "builder_create_role": "role",
}


def _link(kind: str, item_id: str) -> str:
    try:
        return link_for(kind, item_id)
    except KeyError:
        return ""


def _title(result: dict[str, Any], args: dict[str, Any], fallback: str) -> str:
    """Nazwa z wyniku narzędzia, a gdy go brak (np. proces), z przesłanej specyfikacji."""
    spec = args.get("spec")
    for source in (result, spec if isinstance(spec, dict) else {}, args):
        for key in ("name", "title"):
            if isinstance(source.get(key), str) and source[key]:
                return str(source[key])
    return fallback


def _wrap(
    tool: mcp_gateway.BuiltinTool, sessionmaker: async_sessionmaker[AsyncSession]
) -> mcp_gateway.BuiltinTool:
    name = tool.name
    inner = tool.handler
    guard = GUARDED.get(name)
    creates = CREATING.get(name)
    saves_record = name == "builder_save_record"
    if not (guard or creates or saves_record):
        return tool
    #: przy tworzeniu można podać ``folder`` (A/B/C), brakujące foldery powstają
    placed = creates if creates in folders.KINDS else None
    if placed:
        tool = replace(tool, input_schema=folders.with_folder_property(tool.input_schema))

    async def handler(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        guide = session.is_guide_grant(grant)
        if guide and (guard or (saves_record and args.get("record_id"))):
            kind, key = guard or ("record", "record_id")
            item_id = args.get(key)
            if isinstance(item_id, str) and item_id:
                async with sessionmaker() as s:
                    opened = (
                        name in DRAFT_TOOLS and await session.open_process(s, grant) == item_id
                    ) or (
                        name in page_helper.DRAFT_TOOLS
                        and await session.helper_page(s, grant) == item_id
                    )
                    if not opened:
                        await session.require_owned(s, grant, kind, item_id, _link(kind, item_id))
        if guide:  # pomocnik strony ma dodatkowe granice
            async with sessionmaker() as s:
                args = await page_helper.restrict(s, grant, name, args)
        path = str(args.get("folder") or "").strip() if placed else ""
        result = await inner(
            grant, {k: v for k, v in args.items() if k != "folder"} if placed else args
        )
        if path and placed and isinstance(result, dict) and isinstance(result.get("id"), str):
            try:
                result = {
                    **result,
                    **await folders.place(sessionmaker, grant, placed, result["id"], path),
                }
            except (
                DomainError
            ) as exc:  # element już powstał, więc zgłaszamy tylko to, czego nie udało się ustawić
                result = {
                    **result,
                    "folder_error": f"Element utworzono, ale nie trafił do folderu: {exc.message}",
                }
        if guide and isinstance(result, dict) and isinstance(result.get("id"), str):
            if creates:
                kind, title, link = (
                    creates,
                    _title(result, args, result["id"]),
                    result.get("link") or "",
                )
            elif saves_record and not args.get("record_id"):
                kind, title, link = "record", "Rekord", result.get("link") or ""
            else:
                return result
            async with sessionmaker() as s:
                await session.register(s, grant, kind, result["id"], title, str(link))
                await s.commit()
        return result

    return replace(tool, handler=handler)


def guard_tools(
    tools: dict[str, mcp_gateway.BuiltinTool], sessionmaker: async_sessionmaker[AsyncSession]
) -> dict[str, mcp_gateway.BuiltinTool]:
    return {name: _wrap(tool, sessionmaker) for name, tool in tools.items()}


def session_tool(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> mcp_gateway.BuiltinTool:
    async def session_list(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            return {"items": await session.list_items(s, grant)}

    return mcp_gateway.BuiltinTool(
        name=session.SESSION_TOOL,
        description=(
            "Lista elementów utworzonych w tej rozmowie (typ, id, nazwa, link). "
            "Tylko je możesz zmieniać i usuwać."
        ),
        input_schema={"type": "object", "properties": {}},
        handler=session_list,
        read_only=True,
    )
