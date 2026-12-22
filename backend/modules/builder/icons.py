# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie Budowniczego: własna ikona elementu z pliku (załącznik rozmowy, plik z odpowiedzi usługi).

Kadrowanie i zmniejszanie robi człowiek w edytorze ikony. Agent ustawia gotowy mały obraz
albo usuwa ikonę (element wraca do ikony domyślnej).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import files, identity, mcp_gateway
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

ICON_TOOL = "builder_set_icon"

_P = identity.Permission
#: rodzaj elementu → uprawnienie do jego zmiany (to samo, co w API modułu)
ICON_PERMS: dict[str, identity.Permission] = {
    "service": _P.SERVICE_MANAGE,
    "skill": _P.SKILL_MANAGE,
    "knowledge": _P.SKILL_MANAGE,
    "agent": _P.AGENT_MANAGE,
    "process": _P.PROCESS_MANAGE,
    "object": _P.OBJECT_MANAGE,
    "page": _P.OBJECT_MANAGE,
    "trigger": _P.TRIGGER_MANAGE,
    "mcp": _P.MCP_MANAGE,
}


def _str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    return value.strip() if isinstance(value, str) else ""


def icon_tool(sessionmaker: async_sessionmaker[AsyncSession]) -> mcp_gateway.BuiltinTool:
    async def set_icon(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        kind, item_id = _str(args, "kind"), _str(args, "id")
        if kind not in ICON_PERMS or not item_id:
            raise DomainError(
                "builder.bad_args", f"kind to jeden z: {', '.join(ICON_PERMS)}, id to id elementu."
            )
        file_ref = args.get("file")
        fid = files.file_id(file_ref) if file_ref is not None else None
        if file_ref is not None and not fid:
            raise DomainError("builder.bad_args", 'file to id pliku albo odnośnik {"$file": …}.')
        link = link_for(kind, item_id)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, ICON_PERMS[kind])
            await session.require_owned(s, grant, kind, item_id, link)
            await files.icons.ensure_can_edit(s, actor, kind, item_id)
            await ensure_quota(s, grant)
            if fid:
                try:
                    row = await files.icons.set_from_file(
                        s, kind, item_id, fid, updated_by=actor.user_id
                    )
                except DomainError as exc:
                    raise explain(exc) from None
                audit_write(s, grant, f"builder.{kind}.icon", kind, item_id, file_id=fid)
                await s.commit()
                return {"kind": kind, "id": item_id, "icon": row.content_type, "link": link}
            removed = await files.icons.delete_icon(s, kind, item_id)
            audit_write(s, grant, f"builder.{kind}.icon_removed", kind, item_id)
            await s.commit()
            return {"kind": kind, "id": item_id, "removed": removed, "link": link}

    return mcp_gateway.BuiltinTool(
        name=ICON_TOOL,
        description=(
            "Ustawia własną ikonę elementu (kafelek zamiast ikony domyślnej) z pliku obrazu PNG, JPEG, WebP "
            "albo GIF do 256 KB, np. załącznika rozmowy. Obraz powinien być kwadratowy. "
            "Bez file usuwa ikonę. Przycięcie fragmentu zdjęcia robi człowiek w edytorze ikony (link)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(ICON_PERMS)},
                "id": {"type": "string"},
                "file": {
                    "description": 'id pliku albo odnośnik {"$file": {"id": …}}',
                    "type": ["string", "object"],
                },
            },
            "required": ["kind", "id"],
        },
        handler=set_icon,
    )
