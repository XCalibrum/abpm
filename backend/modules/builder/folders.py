# SPDX-License-Identifier: LicenseRef-ABPM
"""Foldery w Budowniczym: parametr ``folder`` („A/B/C”) przy tworzeniu zasobów i narzędzie przenoszenia.

Każdy rodzaj zasobów ma własne drzewo folderów użytkownika (``identity.folders.SCOPES``). Brakujące foldery powstają.
Folder ustawia się z uprawnieniami osoby, w której imieniu pracuje agent, i tylko dla jej własnych zasobów.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import (
    agents,
    form_library,
    guides,
    identity,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    triggers,
)
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

FOLDER_TOOL = "builder_move_to_folder"
FOLDER_PROPERTY = {
    "type": "string",
    "description": (
        "Folder, do którego trafi nowy element, np. Klienci/Faktury/2026. Brakujące foldery powstają. "
        "Pusty albo brak: katalog główny."
    ),
}

_P = identity.Permission
#: rodzaj → (model, uprawnienie do jego zmiany); drzewo folderów wynika z ``model.folder_scope``
KINDS: dict[str, tuple[Any, identity.Permission]] = {
    "agent": (agents.Agent, _P.AGENT_MANAGE),
    "skill": (agents.LibrarySkill, _P.SKILL_MANAGE),
    "knowledge": (agents.LibraryKnowledge, _P.SKILL_MANAGE),
    "process": (processes.Process, _P.PROCESS_MANAGE),
    "service": (services.Service, _P.SERVICE_MANAGE),
    "mcp": (mcp_gateway.McpServer, _P.MCP_MANAGE),
    "trigger": (triggers.TriggerService, _P.TRIGGER_MANAGE),
    "object": (objects.ObjectDef, _P.OBJECT_MANAGE),
    "page": (pages.Page, _P.OBJECT_MANAGE),
    "form_template": (form_library.FormTemplate, _P.FORM_USE),
    "guide": (guides.Guide, _P.GUIDE_MANAGE),
}


async def place(
    sessionmaker: async_sessionmaker[AsyncSession],
    grant: mcp_gateway.Grant,
    kind: str,
    item_id: str,
    path: str,
    *,
    action: str = "folder",
) -> dict[str, Any]:
    """Przenosi zasób do folderu „A/B/C” (pusta ścieżka = katalog główny). Zwraca ``{"folder": ścieżka}``."""
    model, permission = KINDS[kind]
    async with sessionmaker() as s:
        actor = await actor_for(s, grant, permission)
        row = await s.get(model, item_id)
        if row is None:
            raise DomainError("builder.not_found", "Nie ma takiego elementu.")
        try:
            identity.access.ensure_edit(actor, row, kind)
            folder = await identity.folders.ensure_path(s, actor, model.folder_scope, path)
            await identity.library.set_meta(s, actor, row, folder_id=folder.id if folder else None)
        except DomainError as exc:
            await s.rollback()
            raise explain(exc) from None
        shown = "/".join(identity.folders.split_path(path))
        audit_write(s, grant, f"builder.{kind}.{action}", kind, item_id, folder=shown)
        await s.commit()
        return {"folder": shown}


def with_folder_property(schema: dict[str, Any]) -> dict[str, Any]:
    props = {**(schema.get("properties") or {}), "folder": FOLDER_PROPERTY}
    return {**schema, "properties": props}


def move_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def move(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = str(args.get("kind") or ""), str(args.get("id") or "")
        if kind not in KINDS or not item_id:
            raise DomainError(
                "builder.bad_args",
                f"Podaj kind ({', '.join(KINDS)}), id i folder (A/B/C, pusty = katalog główny).",
            )
        link = link_for(kind, item_id)
        async with sessionmaker() as s:
            await actor_for(s, grant, KINDS[kind][1])
            await session.require_owned(s, grant, kind, item_id, link)
            await ensure_quota(s, grant)
        out = await place(
            sessionmaker, grant, kind, item_id, str(args.get("folder") or ""), action="move"
        )
        return {"kind": kind, "id": item_id, "link": link, **out}

    return mcp_gateway.BuiltinTool(
        name=FOLDER_TOOL,
        description=(
            "Przenosi element do folderu użytkownika. Folder podaj jako ścieżkę A/B/C, brakujące foldery powstaną. "
            "Pusty folder przenosi do katalogu głównego. Każdy rodzaj elementów ma własne drzewo folderów, a przenosić "
            "można tylko własne elementy. Nowy element od razu trafia do folderu, jeśli przy tworzeniu podasz folder."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(KINDS)},
                "id": {"type": "string"},
                "folder": {
                    "type": "string",
                    "description": "Ścieżka folderu A/B/C, pusta = katalog główny",
                },
            },
            "required": ["kind", "id"],
        },
        handler=move,
        read_only=False,
    )
