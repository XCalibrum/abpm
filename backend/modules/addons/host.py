# SPDX-License-Identifier: LicenseRef-ABPM
"""Wąskie API, które dostaje dodatek. Dodatek nie importuje modułów XBPM, tylko woła ``Host``.

Metody zmieniające dane działają na sesji żądania, commit należy do wołającego.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session
from modules import agents, mcp_gateway
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require

API_VERSION = 1


class Host:
    """``container`` to kontener aplikacji (``app.wiring.Container``)."""

    api_version = API_VERSION
    #: zależności FastAPI dla tras dodatku
    db_session = staticmethod(db_session)
    current_user = staticmethod(current_user)

    def __init__(self, addon_id: str, data_dir: Path, container: Callable[[], Any]) -> None:
        self.addon_id = addon_id
        self.data_dir = data_dir
        self._container = container
        self.admin = require(Permission.SERVER_EXECUTE)
        #: zależność FastAPI dla wybranego uprawnienia, np. ``require("settings.manage")``
        self.require = lambda name: require(Permission(name))
        #: interpreter, którym dodatek uruchamia swoje procesy (np. serwery MCP stdio)
        self.python = sys.executable

    async def ask_ai(
        self,
        prompt: str,
        *,
        system: str = "",
        runtime: str = "",
        model: str = "",
        owner_id: str | None = None,
        timeout: float = 180.0,
    ) -> str:
        """Krótkie zapytanie do AI bez narzędzi. Pusty ``runtime`` = model z „AI poola systemowego”."""
        result: str = await self._container().runs.complete(
            prompt,
            system,
            timeout,
            "process",
            kind=f"addon_{self.addon_id}"[:32],
            owner_id=owner_id,
            choice=(runtime, model or None) if runtime else None,
        )
        return result

    # -------------------------------------------------------- serwery MCP

    async def save_mcp_server(
        self,
        s: AsyncSession,
        actor: Principal,
        *,
        server_id: str | None,
        name: str,
        args: list[str],
    ) -> str:
        """Tworzy albo aktualizuje serwer MCP (stdio, ``python *args``) i wykrywa jego narzędzia."""
        fields: dict[str, Any] = {
            "name": name,
            "transport": "stdio",
            "command": self.python,
            "args": args,
        }
        server = None
        if server_id:
            try:
                server = await mcp_gateway.update_server(s, actor, server_id, **fields)
            except NotFound:
                server = None  # ktoś usunął serwer w zakładce MCP
        if server is None:
            server = await mcp_gateway.create_server(s, actor, **fields)
        await mcp_gateway.discover(s, server, gateway=self._container().services)
        return str(server.id)

    async def mcp_server(self, s: AsyncSession, server_id: str) -> dict[str, Any] | None:
        try:
            server = await mcp_gateway.get_server(s, server_id)
        except NotFound:
            return None
        return {"id": server.id, "name": server.name, "error": server.last_error}

    async def delete_mcp_server(self, s: AsyncSession, actor: Principal, server_id: str) -> None:
        """Odpina serwer od skilli i go usuwa."""
        for skill in await agents.mcp_server_skills(s, server_id):
            await agents.detach_from_skill(s, actor, skill["id"], "mcp_servers", server_id)
        try:
            await mcp_gateway.delete_server(s, server_id, actor)
        except NotFound:
            return

    async def mcp_server_usage(
        self, s: AsyncSession, actor: Principal, server_id: str
    ) -> dict[str, Any]:
        """Skille (z wybranymi narzędziami) i agenci korzystający z serwera."""
        if await self.mcp_server(s, server_id) is None:
            return {"skills": [], "agents": []}
        skills = []
        for item in await agents.mcp_server_skills(s, server_id, actor):
            skill = await agents.get_skill(s, item["id"])
            picked = (skill.mcp_tool_filter or {}).get(server_id)
            skills.append({**item, "tools": picked})
        used = await agents.mcp_server_usage(s, server_id, actor)
        return {"skills": skills, "agents": [{"id": a["id"], "name": a["name"]} for a in used]}

    # -------------------------------------------------------- skille

    async def skills(self, s: AsyncSession, actor: Principal, q: str = "") -> list[dict[str, Any]]:
        rows, _ = await agents.list_skills(s, actor, limit=50, q=q)
        return [
            {"id": k.id, "name": k.name, "mcp_servers": list(k.mcp_servers or [])} for k in rows
        ]

    async def set_skill_server(
        self, s: AsyncSession, actor: Principal, skill_id: str, server_id: str, attached: bool
    ) -> None:
        skill = await agents.get_skill(s, skill_id)
        body = agents.as_skill_in(skill)
        others = [i for i in body.mcp_servers if i != server_id]
        data = body.model_dump()
        data["mcp_servers"] = [*others, server_id] if attached else others
        if not attached:
            data["mcp_tool_filter"].pop(server_id, None)
        await agents.update_skill(s, actor, skill_id, agents.SkillIn.model_validate(data))

    async def create_skill(
        self, s: AsyncSession, actor: Principal, name: str, instructions: str, server_id: str
    ) -> str:
        body = agents.SkillIn(name=name, instructions=instructions, mcp_servers=[server_id])
        return str((await agents.create_skill(s, actor, body)).id)


__all__ = ["API_VERSION", "Host"]
