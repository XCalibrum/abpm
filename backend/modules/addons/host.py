# SPDX-License-Identifier: LicenseRef-ABPM
"""Wąskie API, które dostaje dodatek. Dodatek nie importuje modułów XBPM, tylko woła ``Host``.

Metody zmieniające dane działają na sesji żądania, commit należy do wołającego.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.redaction import redact
from app.deps import db_session
from modules import agents, audit, mcp_gateway, processes, triggers
from modules.identity import Permission, Principal, access
from modules.identity.deps import current_user, require

API_VERSION = 1
#: ile znaków argumentów narzędzia trafia do audytu
MAX_AUDIT_ARGS = 2000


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

    # -------------------------------------------------------- dostęp do danych dodatku
    # Dodatek trzyma swoje elementy (właściciel i widoczność), a dostępy osób i grup platforma: patrz
    # ``router.share_kinds`` w ``AGENT.md``.

    def can_view(self, actor: Principal, item_id: str, owner_id: str, visibility: str) -> bool:
        return access.can_view(actor, owner_id, visibility, item_id)

    def can_edit(self, actor: Principal, owner_id: str) -> bool:
        return access.can_edit(actor, owner_id)

    # -------------------------------------------------------- procesy

    async def processes(
        self, s: AsyncSession, actor: Principal, q: str = "", limit: int = 20, offset: int = 0
    ) -> dict[str, Any]:
        """Strona procesów, które ta osoba widzi i może uruchomić z listy."""
        rows = await processes.list_processes(s, actor, q=q)
        ready = await processes.startable_ids(s, [p.id for p in rows])
        found = [{"id": p.id, "name": p.name} for p in rows if p.id in ready]
        return {"items": found[offset : offset + limit], "total": len(found)}

    async def process(
        self, s: AsyncSession, actor: Principal, process_id: str
    ) -> dict[str, Any] | None:
        """Nazwa, pola startu i czy da się uruchomić. ``None``, gdy osoba nie ma dostępu do procesu."""
        try:
            row = await processes.get_for(s, actor, process_id)
        except NotFound:
            return None
        startable = row.id in await processes.startable_ids(s, [row.id])
        inputs: list[dict[str, Any]] = []
        if startable:
            spec = await processes.published_spec(s, row)
            inputs = [f.model_dump(mode="json") for f in spec.inputs.input_fields()]
        return {"id": row.id, "name": row.name, "startable": startable, "inputs": inputs}

    async def start_process(
        self,
        s: AsyncSession,
        actor: Principal,
        process_id: str,
        *,
        values: dict[str, Any] | None = None,
        input_text: str = "",
        label: str = "",
    ) -> str:
        """Start jako ta osoba (jej uprawnienia, opublikowana wersja). Sam zatwierdza transakcję, jak silnik.
        ``values`` pochodzą od człowieka (dane zaufane), nie wolno tu podawać treści z zewnątrz."""
        actor.require(Permission.PROCESS_RUN)
        run = await self._container().engine.start(
            s,
            actor,
            process_id,
            input_text,
            values=values,
            source={"kind": "manual", "label": label or self.addon_id},
        )
        return str(run.id)

    # -------------------------------------------------------- agenci

    async def agents(
        self, s: AsyncSession, actor: Principal, q: str = "", limit: int = 20, offset: int = 0
    ) -> dict[str, Any]:
        """Strona agentów, których ta osoba widzi i może uruchomić."""
        actor.require(Permission.AGENT_RUN)
        page = await agents.page_agents(s, actor, q=q, limit=limit, offset=offset)
        items = [{"id": a.id, "name": a.name} for a in page.listed.items]
        return {"items": items, "total": page.listed.total}

    async def agent(
        self, s: AsyncSession, actor: Principal, agent_id: str
    ) -> dict[str, Any] | None:
        """``None``, gdy osoba nie ma dostępu do agenta."""
        try:
            row = await agents.get_for(s, actor, agent_id)
        except NotFound:
            return None
        return {"id": row.id, "name": row.name}

    async def run_agent(self, s: AsyncSession, actor: Principal, agent_id: str, prompt: str) -> str:
        """Przebieg agenta jako ta osoba, na jej żądanie: skille i narzędzia agenta, dziennik skutków i bariera
        jak w każdym przebiegu. ``prompt`` musi pochodzić od człowieka, nie wolno tu podawać treści z zewnątrz.
        Sam zatwierdza transakcję."""
        actor.require(Permission.AGENT_RUN)
        row = await agents.get_for(s, actor, agent_id)
        await s.commit()  # przebieg zakłada własną sesję
        run = await self._container().runs.start(
            agent_id=row.id,
            prompt=prompt,
            owner_id=actor.user_id,
        )
        audit.record(
            s,
            action="agent.run",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="agent",
            target_id=row.id,
            run_id=run.id,
            data={"name": row.name, "addon": self.addon_id},
        )
        await s.commit()
        return str(run.id)

    # -------------------------------------------------------- narzędzia serwerów MCP

    async def mcp_servers(
        self, s: AsyncSession, actor: Principal, q: str = "", limit: int = 20, offset: int = 0
    ) -> dict[str, Any]:
        actor.require(Permission.MCP_VIEW)
        rows, total = await mcp_gateway.search_servers(
            s, q=q, limit=limit, offset=offset, actor=actor
        )
        return {
            "items": [{"id": r.id, "name": r.name, "tools": len(r.tools)} for r in rows],
            "total": total,
        }

    async def mcp_tools(
        self, s: AsyncSession, actor: Principal, server_id: str
    ) -> dict[str, Any] | None:
        """Serwer z narzędziami (nazwa, opis, schemat). ``None``, gdy osoba nie ma do niego dostępu."""
        try:
            server = await mcp_gateway.get_server(s, server_id)
            access.ensure_view(actor, server, "serwer MCP")
        except NotFound:
            return None
        return {"id": server.id, "name": server.name, "tools": server.tools}

    async def call_mcp_tool(
        self,
        s: AsyncSession,
        actor: Principal,
        server_id: str,
        tool: str,
        arguments: dict[str, Any],
    ) -> str:
        """Jedno wywołanie narzędzia na żądanie człowieka: wymaga prawa uruchamiania i dostępu do serwera,
        zawsze zostaje w audycie (sam zatwierdza transakcję). To nie jest przebieg agenta, więc argumenty
        muszą pochodzić od człowieka: nie wolno tu podawać treści z zewnątrz."""
        actor.require(Permission.PROCESS_RUN)
        server = await mcp_gateway.get_server(s, server_id)
        access.ensure_view(actor, server, "serwer MCP")
        if tool not in {t.get("name") for t in server.tools}:
            raise NotFound("narzędzie serwera MCP", tool)
        await s.commit()  # bez otwartej transakcji na czas wywołania
        ok = False
        try:
            result = await mcp_gateway.call_tool(
                server, tool, arguments, gateway=self._container().services
            )
            ok = True
            return result
        finally:
            shown = json.dumps(redact(arguments), ensure_ascii=False, default=str)
            audit.record(
                s,
                action="mcp_server.call",
                actor_type=audit.ActorType.USER,
                actor_id=actor.user_id,
                outcome="success" if ok else "failure",
                target_type="mcp_server",
                target_id=server.id,
                data={
                    "name": server.name,
                    "tool": tool,
                    "addon": self.addon_id,
                    "args": shown[:MAX_AUDIT_ARGS],
                },
            )
            await s.commit()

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

    # -------------------------------------------------------- usługi wyzwalające
    # Zdarzenia daje ``router.trigger_stream(source)`` dodatku: generator, który oddaje ``None``, gdy źródło jest
    # gotowe, potem ładunki (dict). Działa na węźle prowadzącym pracę w tle, dziennik i start procesów robi XBPM.

    async def triggers(self, s: AsyncSession) -> list[dict[str, Any]]:
        """Usługi wyzwalające założone przez ten dodatek (źródło w ``config.source``)."""
        return [triggers.to_dict(v) for v in await triggers.addon_services(s, self.addon_id)]

    async def save_trigger(
        self,
        s: AsyncSession,
        actor: Principal,
        *,
        trigger_id: str | None,
        name: str,
        event_name: str,
        source: dict[str, Any],
        label: str = "",
        path: str = "",
        sample: dict[str, Any] | None = None,
    ) -> str:
        """Tworzy albo zmienia usługę. ``path`` to strona źródła w dodatku (względem ``/addons/<id>``), ``sample``
        to przykładowy ładunek, z którego projektuje się start procesu."""
        svc = await triggers.save_addon(
            s,
            actor,
            self.addon_id,
            service_id=trigger_id,
            name=name,
            event_name=event_name,
            source=source,
            label=label,
            path=path,
            sample=sample,
        )
        return str(svc.id)

    async def _own_trigger(self, s: AsyncSession, trigger_id: str) -> None:
        if trigger_id not in {v.id for v in await triggers.addon_services(s, self.addon_id)}:
            raise NotFound("usługa wyzwalająca", trigger_id)

    async def set_trigger_enabled(self, s: AsyncSession, trigger_id: str, enabled: bool) -> None:
        await self._own_trigger(s, trigger_id)
        await triggers.set_enabled(s, trigger_id, enabled)

    async def delete_trigger(self, s: AsyncSession, trigger_id: str) -> None:
        """Usuwa usługę razem z jej dziennikiem zdarzeń."""
        await self._own_trigger(s, trigger_id)
        await triggers.delete_service(s, trigger_id)


__all__ = ["API_VERSION", "Host"]
