# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: widoczność zasobu (prywatny albo publiczny). Poświadczeń agent nie udostępnia."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, identity, mcp_gateway, objects, services, sharing, triggers
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

VISIBILITY_TOOL = "builder_set_visibility"
SHARE_USERS_TOOL = "builder_share_with_users"
ACCESS_TOOL = "builder_user_access"
MAX_LIMIT = 50

_P = identity.Permission
#: rodzaj → (model, uprawnienie do jego zmiany)
KINDS: dict[str, tuple[Any, identity.Permission]] = {
    "service": (services.Service, _P.SERVICE_MANAGE),
    "mcp": (mcp_gateway.McpServer, _P.MCP_MANAGE),
    "trigger": (triggers.TriggerService, _P.TRIGGER_MANAGE),
    "knowledge": (agents.LibraryKnowledge, _P.SKILL_MANAGE),
    "skill": (agents.LibrarySkill, _P.SKILL_MANAGE),
    "object": (objects.ObjectDef, _P.OBJECT_MANAGE),
}
#: rodzaj folderu → uprawnienie do zmiany jego dostępu
FOLDER_PERMISSIONS: dict[str, identity.Permission] = {
    "agents": _P.AGENT_MANAGE,
    "processes": _P.PROCESS_MANAGE,
    "skills": _P.SKILL_MANAGE,
    "knowledge": _P.SKILL_MANAGE,
    "services": _P.SERVICE_MANAGE,
    "mcp": _P.MCP_MANAGE,
    "triggers": _P.TRIGGER_MANAGE,
    "library": _P.LIBRARY_MANAGE,
    "objects": _P.OBJECT_MANAGE,
}
ALL_KINDS = (*KINDS, "folder")
FOLDER_ARGS = {
    "scope": {"type": "string", "enum": list(FOLDER_PERMISSIONS)},
    "path": {"type": "string", "description": "Folder „A/B/C” (tylko kind=folder)"},
}


async def _folder(
    s: AsyncSession, grant: mcp_gateway.Grant, args: dict[str, Any]
) -> tuple[identity.Principal, str]:
    """Własny folder wskazany rodzajem i ścieżką."""
    scope, path = str(args.get("scope") or ""), str(args.get("path") or "")
    if scope not in FOLDER_PERMISSIONS or not path:
        raise DomainError(
            "builder.bad_args",
            f"Dla folderu podaj scope ({', '.join(FOLDER_PERMISSIONS)}) i path (A/B/C).",
        )
    actor = await actor_for(s, grant, FOLDER_PERMISSIONS[scope])
    folder = await identity.folders.find_path(s, actor, scope, path)
    if folder is None:
        raise DomainError("builder.not_found", f"Nie ma folderu {path}.")
    return actor, folder.id


def visibility_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def set_visibility(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = str(args.get("kind") or ""), str(args.get("id") or "")
        visibility = args.get("visibility")
        if kind == "folder" and visibility in ("private", "public"):
            async with sessionmaker() as s:
                actor, folder_id = await _folder(s, grant, args)
                await ensure_quota(s, grant)
                try:
                    await sharing.set_visibility(s, actor, kind, folder_id, visibility)
                except DomainError as exc:
                    raise explain(exc) from None
                audit_write(s, grant, "builder.folder.visibility", kind, folder_id, to=visibility)
                await s.commit()
            return {"kind": kind, "id": folder_id, "visibility": visibility}
        if kind not in KINDS or not item_id or visibility not in ("private", "public"):
            raise DomainError(
                "builder.bad_args",
                f"Podaj kind ({', '.join(KINDS)}), id i visibility (private albo public).",
            )
        model, permission = KINDS[kind]
        link = link_for(kind, item_id)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, permission)
            await session.require_owned(s, grant, kind, item_id, link)
            await ensure_quota(s, grant)
            row = await s.get(model, item_id)
            if row is None:
                raise DomainError("builder.not_found", "Nie ma takiego elementu.")
            try:
                identity.access.ensure_edit(actor, row, kind)
            except DomainError as exc:
                raise explain(exc) from None
            try:
                await sharing.set_visibility(s, actor, kind, item_id, visibility)
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(s, grant, f"builder.{kind}.visibility", kind, item_id, to=visibility)
            await s.commit()
            return {"kind": kind, "id": item_id, "visibility": visibility, "link": link}

    return mcp_gateway.BuiltinTool(
        name=VISIBILITY_TOOL,
        description=(
            "Ustawia widoczność: private (widzi i używa tylko właściciel i wskazane osoby) albo public (widzą i używają "
            "wszyscy, zmienia właściciel). Nowe elementy są prywatne. Publikuj tylko, gdy użytkownik o to prosi. "
            "Zasób można upublicznić dopiero po upublicznieniu elementów, z których korzysta (skille, wiedza, usługi, obiekty). "
            "Obiekt (kind=object): kto go widzi, czyta i zmienia rekordy według swoich uprawnień, definicję zmienia "
            "tylko właściciel. "
            "Widoczność poświadczeń zmienia człowiek w UI. Foldery (kind=folder, scope i path) są domyślnie publiczne, "
            "prywatny folder ukrywa przed innymi także to, co w nim leży."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(ALL_KINDS)},
                **FOLDER_ARGS,
                "id": {"type": "string"},
                "visibility": {"type": "string", "enum": ["private", "public"]},
            },
            "required": ["kind", "visibility"],
        },
        handler=set_visibility,
    )


def share_users_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def share_with_users(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = str(args.get("kind") or ""), str(args.get("id") or "")
        names = args.get("usernames")
        folder = kind == "folder"
        if (not folder and (kind not in KINDS or not item_id)) or not isinstance(names, list):
            raise DomainError(
                "builder.bad_args",
                f"Podaj kind ({', '.join(KINDS)}), id i usernames (lista loginów, pusta odbiera dostęp wszystkim).",
            )
        link = "" if folder else link_for(kind, item_id)
        async with sessionmaker() as s:
            if folder:
                actor, item_id = await _folder(s, grant, args)
            else:
                actor = await actor_for(s, grant, KINDS[kind][1])
                await session.require_owned(s, grant, kind, item_id, link)
            await ensure_quota(s, grant)
            rows = await s.execute(
                select(identity.User.id, identity.User.username).where(
                    identity.User.username.in_([str(n) for n in names])
                )
            )
            found = {username: uid for uid, username in rows.all()}
            missing = [str(n) for n in names if str(n) not in found]
            if missing:
                raise DomainError(
                    "builder.not_found", "Nie ma użytkowników: " + ", ".join(missing) + "."
                )
            try:
                out = await sharing.set_users(s, actor, kind, item_id, list(found.values()))
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(s, grant, f"builder.{kind}.share", kind, item_id, users=sorted(found))
            await s.commit()
            return {
                "kind": kind,
                "id": item_id,
                "users": [u["username"] for u in out["users"]],
                "link": link,
            }

    return mcp_gateway.BuiltinTool(
        name=SHARE_USERS_TOOL,
        description=(
            "Ustawia, którzy użytkownicy poza właścicielem widzą i używają prywatnego zasobu (nie zmieniają go). "
            "Podaj loginy, pusta lista odbiera dostęp. Osoby dostają też dostęp do prywatnych elementów, z których "
            "zasób korzysta. Rób to tylko, gdy użytkownik o to prosi."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(ALL_KINDS)},
                **FOLDER_ARGS,
                "id": {"type": "string"},
                "usernames": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["kind", "usernames"],
        },
        handler=share_with_users,
    )


def access_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def user_access(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, username = str(args.get("kind") or ""), str(args.get("username") or "")
        if kind not in sharing.KINDS or not username:
            raise DomainError(
                "builder.bad_args",
                f"Podaj kind ({', '.join(sharing.KINDS)}) i username (login użytkownika).",
            )
        limit = min(max(int(args.get("limit") or 20), 1), MAX_LIMIT)
        offset = max(int(args.get("offset") or 0), 0)
        async with sessionmaker() as s:
            await actor_for(s, grant, identity.Permission.USER_MANAGE)
            user_id = await s.scalar(
                select(identity.User.id).where(identity.User.username == username)
            )
            if user_id is None:
                raise DomainError("builder.not_found", f"Nie ma użytkownika {username}.")
            return await sharing.access_of(
                s,
                user_id,
                kind,
                str(args.get("q") or ""),
                limit,
                offset,
                include_public=bool(args.get("include_public")),
            )

    return mcp_gateway.BuiltinTool(
        name=ACCESS_TOOL,
        description=(
            "Podsumowanie dostępu użytkownika do elementów jednego rodzaju: właściciel, wskazany wprost albo przez "
            "grupę (z nazwami grup). Domyślnie bez elementów publicznych (include_public je dodaje). Wynik jest "
            "stronicowany (limit do 50, offset) i można szukać po nazwie (q). Wymaga uprawnienia do zarządzania "
            "użytkownikami."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "kind": {"type": "string", "enum": list(sharing.KINDS)},
                "q": {"type": "string"},
                "limit": {"type": "integer"},
                "offset": {"type": "integer"},
                "include_public": {"type": "boolean"},
            },
            "required": ["username", "kind"],
        },
        handler=user_access,
    )
