# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego dla ról. Usuwanie roli i uprawnienia administracyjne zostają u człowieka."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, link_for

LIST_ROLES, CREATE_ROLE, UPDATE_ROLE = (
    "builder_list_roles",
    "builder_create_role",
    "builder_update_role",
)
ROLE_TOOLS = (LIST_ROLES, CREATE_ROLE, UPDATE_ROLE)

ESCALATION = (
    "Uprawnienia administracyjne (w tym zarządzanie użytkownikami) nadaje i odbiera tylko człowiek "
    "w Użytkownikach i grupach."
)


def _human_only() -> frozenset[str]:
    return frozenset(str(p) for p in identity.PERMISSION_GROUPS["admin"])


def _permissions(args: dict[str, Any]) -> list[str] | None:
    value = args.get("permissions")
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
        raise DomainError("builder.bad_args", "permissions musi być listą kluczy uprawnień.")
    if _human_only() & set(value):
        raise DomainError("builder.escalation", ESCALATION)
    return value


def _view(role: identity.roles.RoleInfo) -> dict[str, Any]:
    return {
        "id": role.key,
        "name": role.label,
        "description": role.description,
        "permissions": sorted(role.permissions),
        "builtin": role.builtin,
    }


def role_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_roles(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, identity.Permission.USER_MANAGE)
            return {"items": [_view(r) for r in await identity.roles.list_roles(s)]}

    async def create_role(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        permissions = _permissions(args) or []
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.USER_MANAGE)
            await ensure_quota(s, grant)
            role = await identity.roles.create_role(
                s,
                actor,
                str(args.get("name") or ""),
                str(args.get("description") or ""),
                permissions,
            )
            audit_write(s, grant, "builder.role.create", "role", role.key, name=role.name)
            await s.commit()
            return {**_view(role), "link": link_for("role", role.key)}

    async def update_role(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        key = str(args.get("id") or "")
        if not key:
            raise DomainError("builder.bad_args", "Podaj id roli z builder_list_roles.")
        permissions = _permissions(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.USER_MANAGE)
            await ensure_quota(s, grant)
            if _human_only() & (await identity.roles.get_role(s, key)).permissions:
                raise DomainError("builder.escalation", ESCALATION)
            role = await identity.roles.update_role(
                s,
                actor,
                key,
                name=args.get("name") if isinstance(args.get("name"), str) else None,
                description=args.get("description")
                if isinstance(args.get("description"), str)
                else None,
                permissions=permissions,
            )
            audit_write(s, grant, "builder.role.update", "role", key)
            await s.commit()
            return {**_view(role), "link": link_for("role", key)}

    allowed = sorted(str(p) for p in identity.Permission if str(p) not in _human_only())
    fields = {
        "name": {"type": "string", "description": "nazwa roli, do 80 znaków"},
        "description": {"type": "string"},
        "permissions": {"type": "array", "items": {"type": "string", "enum": allowed}},
    }
    return {
        LIST_ROLES: mcp_gateway.BuiltinTool(
            name=LIST_ROLES,
            description=(
                "Role użytkowników (id, nazwa, uprawnienia). Wymaga uprawnienia do zarządzania użytkownikami."
            ),
            input_schema={"type": "object", "properties": {}},
            handler=list_roles,
            read_only=True,
        ),
        CREATE_ROLE: mcp_gateway.BuiltinTool(
            name=CREATE_ROLE,
            description=(
                "Tworzy rolę z podanymi uprawnieniami. Możesz nadać tylko uprawnienia, które ma użytkownik, "
                "bez administracyjnych. Rolę przypisuje do kont człowiek."
            ),
            input_schema={"type": "object", "properties": fields, "required": ["name"]},
            handler=create_role,
        ),
        UPDATE_ROLE: mcp_gateway.BuiltinTool(
            name=UPDATE_ROLE,
            description=(
                "Zmienia nazwę, opis albo cały zestaw uprawnień roli. Zmiana działa od razu na konta, które ją mają."
            ),
            input_schema={
                "type": "object",
                "properties": {"id": {"type": "string"}, **fields},
                "required": ["id"],
            },
            handler=update_role,
        ),
    }
