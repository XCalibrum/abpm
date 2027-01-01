# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia MCP „Budowniczy XBPM” — rejestracja (``app/wiring.py``) i dobór narzędzi dla agenta."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.about import about
from modules import engine, human, mcp_gateway, services, sources
from modules.agents import ResolvedAgentSpec
from modules.builder.activity import ACTIVITY_TOOLS, activity_tools
from modules.builder.autonomy import AUTONOMY_TOOL, autonomy_tool
from modules.builder.comments_tools import COMMENT_TOOLS, comment_tools
from modules.builder.compiler import COMPILER_TOOL, compiler_tool
from modules.builder.connector_tools import CONNECTOR_TOOLS, connector_tools
from modules.builder.delete import DELETE_TOOLS, delete_tools
from modules.builder.doctor import DOCTOR_TOOL, doctor_tool
from modules.builder.folders import FOLDER_TOOL, move_tool
from modules.builder.form_templates import FORM_TEMPLATE_TOOLS, form_template_tools
from modules.builder.guard import guard_tools, session_tool
from modules.builder.guides import GUIDE_TOOLS, guide_tools
from modules.builder.icons import ICON_TOOL, icon_tool
from modules.builder.images import IMAGE_TOOLS, image_tools
from modules.builder.mcp_packages import MCP_PACKAGE_TOOLS, mcp_package_tools
from modules.builder.mcp_servers import MCP_TOOLS, mcp_tools
from modules.builder.objects import OBJECT_TOOLS, object_tools
from modules.builder.packages import PACKAGE_TOOLS, package_tools
from modules.builder.pages import PAGE_TOOLS, page_tools
from modules.builder.read import READ_TOOLS, read_tools
from modules.builder.repair import REPAIR_TOOLS, repair_tools
from modules.builder.results import RESULTS_TOOL, results_tool
from modules.builder.roles import ROLE_TOOLS, role_tools
from modules.builder.runs import RUN_TOOLS, run_tools
from modules.builder.schemas import SCHEMA_KINDS, schema_for
from modules.builder.script_check import SCRIPT_TOOL, script_tool
from modules.builder.session import SESSION_TOOL
from modules.builder.triggers import TRIGGER_TOOLS, trigger_tools
from modules.builder.visibility import (
    ACCESS_TOOL,
    SHARE_USERS_TOOL,
    VISIBILITY_TOOL,
    access_tool,
    share_users_tool,
    visibility_tool,
)
from modules.builder.write_resources import (
    AGENT_TOOLS,
    KNOWLEDGE_TOOLS,
    PROCESS_TOOLS,
    SKILL_ONLY_TOOLS,
    write_resource_tools,
)
from modules.builder.write_services import WRITE_TOOLS as SERVICE_WRITE_TOOLS
from modules.builder.write_services import write_tools

SCHEMA_TOOL = "builder_get_schema"
ABOUT_TOOL = "builder_get_about"
#: narzędzia dodatkowe wg zakresu — odczyt (B1); zapis dochodzi w B2–B5
SCOPE_TOOLS: dict[str, tuple[str, ...]] = {
    **READ_TOOLS,
    "services": (
        *READ_TOOLS["services"],
        *SERVICE_WRITE_TOOLS,
        *CONNECTOR_TOOLS,
        VISIBILITY_TOOL,
        SHARE_USERS_TOOL,
    ),
    "mcp": (*MCP_TOOLS, *MCP_PACKAGE_TOOLS),
    "skills": (*READ_TOOLS["skills"], *SKILL_ONLY_TOOLS, VISIBILITY_TOOL, SHARE_USERS_TOOL),
    "knowledge": KNOWLEDGE_TOOLS,
    "agents": (*READ_TOOLS["agents"], *AGENT_TOOLS),
    "processes": (
        *READ_TOOLS["processes"],
        *PROCESS_TOOLS,
        *FORM_TEMPLATE_TOOLS,
        *GUIDE_TOOLS,
        *REPAIR_TOOLS,
        *RUN_TOOLS,
        *ACTIVITY_TOOLS,
        RESULTS_TOOL,
        DOCTOR_TOOL,
        AUTONOMY_TOOL,
        COMPILER_TOOL,
        SCRIPT_TOOL,
        VISIBILITY_TOOL,
        SHARE_USERS_TOOL,
    ),
    "triggers": TRIGGER_TOOLS,
    "objects": (*OBJECT_TOOLS, *CONNECTOR_TOOLS),
    "pages": PAGE_TOOLS,
    "guides": GUIDE_TOOLS,
    "packages": (*PACKAGE_TOOLS, ACCESS_TOOL, *ROLE_TOOLS),
}


#: zakresy, których komplet włącza tryb przewodnika (agent prowadzi użytkownika po rozwiązaniu)
GUIDE_SCOPES = frozenset(
    (
        "services",
        "mcp",
        "skills",
        "knowledge",
        "agents",
        "processes",
        "triggers",
        "objects",
        "pages",
    )
)


def is_guide(spec: ResolvedAgentSpec) -> bool:
    """Tryb przewodnika: skille agenta dają mu wszystkie zakresy budowania (bez nowego pola w specyfikacji)."""
    return GUIDE_SCOPES <= set(spec.builder)


def tools_for(spec: ResolvedAgentSpec) -> list[str]:
    """Narzędzia Budowniczego agenta: bez zakresu — żadnych; z zakresem — schematy + narzędzia zakresu."""
    if not spec.builder:
        return []
    out = [SCHEMA_TOOL, ICON_TOOL, *IMAGE_TOOLS, ABOUT_TOOL, *COMMENT_TOOLS]
    for scope in spec.builder:
        out += SCOPE_TOOLS.get(scope, ())
    if set(spec.builder) - {"packages"}:
        out.append(FOLDER_TOOL)  # przenoszenie do folderów A/B/C (zasoby z folderami)
    if is_guide(spec):
        out += [SESSION_TOOL, *DELETE_TOOLS]
    return list(dict.fromkeys(out))


def builtins(
    sessionmaker: async_sessionmaker[AsyncSession],
    gateway: services.ServiceGateway,
    task_listeners: Callable[[], list[human.TaskListener]] = lambda: [],
    source_index: sources.SourceIndex | None = None,
    runner: engine.Engine | None = None,
) -> dict[str, mcp_gateway.BuiltinTool]:
    """Wszystkie narzędzia Budowniczego (widoczność ogranicza przepustka — ``Grant.builtins``)."""

    async def get_schema(_grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return schema_for(str(args.get("kind", "")))

    async def get_about(_grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        return about()

    return {
        ABOUT_TOOL: mcp_gateway.BuiltinTool(
            name=ABOUT_TOOL,
            description=(
                "O programie XBPM: wersja, właściciel praw, licencja (bezpłatna niekomercyjna i komercyjna) "
                "oraz adres portalu zgłoszeń."
            ),
            input_schema={"type": "object", "properties": {}},
            handler=get_about,
            read_only=True,
        ),
        **guard_tools(
            {
                **write_tools(sessionmaker, gateway),
                **write_resource_tools(sessionmaker, source_index),
                **object_tools(sessionmaker),
                **page_tools(sessionmaker),
                **form_template_tools(sessionmaker),
                **guide_tools(sessionmaker),
                **package_tools(sessionmaker),
                **trigger_tools(sessionmaker),
                **role_tools(sessionmaker),
            },
            sessionmaker,
        ),
        **read_tools(sessionmaker),
        **repair_tools(sessionmaker, task_listeners),
        **run_tools(sessionmaker, runner),
        **activity_tools(sessionmaker),
        **delete_tools(sessionmaker),
        **connector_tools(sessionmaker, gateway),
        **mcp_tools(sessionmaker, gateway),
        **mcp_package_tools(sessionmaker, gateway),
        SESSION_TOOL: session_tool(sessionmaker),
        ICON_TOOL: icon_tool(sessionmaker),
        **image_tools(sessionmaker),
        **comment_tools(sessionmaker),
        VISIBILITY_TOOL: visibility_tool(sessionmaker),
        FOLDER_TOOL: move_tool(sessionmaker),
        SHARE_USERS_TOOL: share_users_tool(sessionmaker),
        ACCESS_TOOL: access_tool(sessionmaker),
        RESULTS_TOOL: results_tool(sessionmaker),
        DOCTOR_TOOL: doctor_tool(sessionmaker),
        AUTONOMY_TOOL: autonomy_tool(sessionmaker),
        COMPILER_TOOL: compiler_tool(sessionmaker),
        SCRIPT_TOOL: script_tool(sessionmaker),
        SCHEMA_TOOL: mcp_gateway.BuiltinTool(
            name=SCHEMA_TOOL,
            description=(
                "Zwraca schemat JSON formatu zasobu XBPM (agent, process, form, service_operation, object, page, mcp) "
                "z przykładem. Wywołaj przed tworzeniem zasobu i nie zgaduj struktury."
            ),
            input_schema={
                "type": "object",
                "properties": {"kind": {"type": "string", "enum": list(SCHEMA_KINDS)}},
                "required": ["kind"],
            },
            handler=get_schema,
        ),
    }
