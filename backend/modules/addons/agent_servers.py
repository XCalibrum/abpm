# SPDX-License-Identifier: LicenseRef-ABPM
"""Serwery MCP, które dodatek obsługuje wewnątrz XBPM (``router.mcp_servers``), np. piloty XBPM Pilot.

To zwykły wpis w zakładce MCP (``transport = "addon"``, ``command`` = dodatek, ``args`` = element), który daje się do
skilla jak każdy inny. Narzędzi nie uruchamia CLI ani proces stdio: przebieg dostaje je w bramie XBPM, więc działają
te same reguły co dla pozostałych narzędzi (audyt, bariera, bliźniak, tryb tylko do odczytu).

``router.mcp_servers = {"catalog": async (item_id) -> list | None, "tools": async (session, actor, item_id) -> list,
"call": async (call, item_id, name, args)}``. Narzędzie: ``name``, ``description``, ``input_schema``, ``read_only``
i ``key`` (odcisk tego, co uruchamia). ``catalog`` oddaje ``None``, gdy elementu już nie ma.

Dodatek nie sprawdza tożsamości: robi to platforma. Człowiek z przepustki to ten, kto uruchomił przebieg (jak w
Budowniczym), bez niego narzędzia nie działają. Działanie z przyrostkiem (nie ``read_only``) ma dodatkowo limit
głębokości łańcucha, limit liczby i barierę na dane spoza firmy.
"""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.taint import CLEAN, Mark
from modules import agents, audit, engine, identity, library, mcp_gateway, runtime, settings
from modules.services import ToolShape

log = logging.getLogger(__name__)

#: wpis w ``McpGrant.builtins``, który przypina narzędzia serwera do przebiegu (nie jest nazwą narzędzia)
MARKER = "addon-mcp:"
MAX_TOOLS = 100
MAX_KEY = 24
MAX_NAME = 64
#: ile działań jeden przebieg może uruchomić i ile razy w oknie czasu można użyć jednego serwera (pętle przez
#: wyzwalacze, których nie widać w łańcuchu przebiegów)
MAX_PER_RUN = 20
MAX_PER_WINDOW = 60
WINDOW = timedelta(minutes=10)
ACTION = "mcp_server.addon_call"


@dataclass
class Press:
    """Działanie wywołane przez agenta. ``Host`` czyta to z kontekstu przy starcie procesu i agenta."""

    run_id: str
    agent_id: str | None
    #: ile takich działań stoi już nad tym przebiegiem
    depth: int
    #: pochodzenie tego, co działanie oddało agentowi
    marks: list[Mark] = field(default_factory=list)
    #: pliki zapisane przez dodatek w tym działaniu (nazwa, treść): trafiają do Biblioteki
    files: list[tuple[str, bytes]] = field(default_factory=list)


@dataclass(frozen=True)
class AgentCall:
    """To, co dodatek dostaje o wywołaniu."""

    session: AsyncSession
    actor: identity.Principal
    run_id: str | None
    foreign: bool


PRESS: ContextVar[Press | None] = ContextVar("xbpm_addon_press", default=None)


def noted(mark: Mark) -> None:
    """``Host`` zgłasza pochodzenie danych, które trafią do agenta w wyniku narzędzia."""
    if (press := PRESS.get()) is not None and mark != CLEAN:
        press.marks.append(mark)


def saved(name: str, data: bytes) -> None:
    """``Host`` zgłasza plik zapisany przez dodatek."""
    if (press := PRESS.get()) is not None:
        press.files.append((name, data))


async def chain_depth(s: AsyncSession, run: runtime.AgentRun) -> int:
    """Głębokość delegacji i działań z przycisków, także przez procesy, które te działania uruchomiły."""
    root = run
    seen = {run.id}
    while root.parent_run_id and root.parent_run_id not in seen:
        parent = await s.get(runtime.AgentRun, root.parent_run_id)
        if parent is None:
            break
        seen.add(parent.id)
        root = parent
    extra = 0
    if root.kind == "process" and root.context_ref:
        current = await s.get(engine.ProcessRun, root.context_ref)
        walked: set[str] = set()
        while current is not None and current.id not in walked:
            walked.add(current.id)
            source = (current.state or {}).get("source") or {}
            extra = max(extra, int(source.get("depth") or 0))
            up = current.parent_run_id
            current = await s.get(engine.ProcessRun, up) if up else None
    return run.depth + extra


def _denied(message: str) -> DomainError:
    return DomainError("addons.press_denied", message, status_code=403)


async def _actor(s: AsyncSession, grant: mcp_gateway.Grant) -> identity.Principal:
    """Człowiek z przepustki, z jego bieżącymi uprawnieniami. Agent nigdy nie ma więcej niż on."""
    user = await s.get(identity.User, grant.user_id) if grant.user_id else None
    if user is None or not user.is_active:
        raise _denied(
            "Ten przebieg nie ma człowieka, w którego imieniu działa, więc nic nie uruchomisz."
        )
    principal = await identity.principal_for(s, user)
    identity.library.set_actor(s, principal.user_id)
    return principal


class AgentServers:
    """Port ``ServiceGateway.addon_mcp``: katalog, przypięcie do przebiegu i narzędzia bramy."""

    def __init__(self, addons: Any, sessionmaker: Any) -> None:
        self.addons = addons
        self.sessionmaker = sessionmaker
        #: sprawdzenie limitu i jego zapis razem
        self._lock = asyncio.Lock()

    def _provider(self, addon_id: str) -> dict[str, Any]:
        declared = getattr(self.addons.load(addon_id).router, "mcp_servers", None)
        if not declared:
            raise DomainError("addons.no_servers", "Ten dodatek nie udostępnia już serwerów MCP.")
        return dict(declared)

    @staticmethod
    def _target(server: Any) -> tuple[str, str]:
        return str(server.command), str(server.args[0]) if server.args else ""

    async def catalog(self, server: Any) -> list[dict[str, Any]]:
        """Narzędzia bez względu na osobę: lista w zakładce MCP i w skillu."""
        addon_id, item_id = self._target(server)
        found = await self._provider(addon_id)["catalog"](item_id)
        if found is None:
            raise DomainError("addons.item_gone", "Tego elementu dodatku już nie ma.")
        return [
            {
                "name": str(t["name"]),
                "description": str(t.get("description") or "")[:500],
                "input_schema": t.get("input_schema") or {"type": "object", "properties": {}},
                "read_only": bool(t.get("read_only")),
            }
            for t in found[:MAX_TOOLS]
        ]

    async def pin(
        self,
        s: AsyncSession,
        server: Any,
        user_id: str,
        only: list[str] | None,
        key: str,
    ) -> tuple[str, list[str]] | None:
        """Wpis do przepustki i nazwy narzędzi na start przebiegu. Odcisk każdego narzędzia zostaje przypięty,
        więc przycisk zmieniony w trakcie przebiegu nie uruchomi czegoś innego, niż agent widział."""
        user = await s.get(identity.User, user_id)
        if user is None or not user.is_active:
            return None
        addon_id, item_id = self._target(server)
        try:
            actor = await identity.principal_for(s, user)
            tools = await self._provider(addon_id)["tools"](s, actor, item_id)
        except DomainError:
            return None
        except Exception:
            log.exception("Narzędzia dodatku %s nie dały się wczytać", addon_id)
            return None
        key = key[:MAX_KEY]
        pinned = {
            str(t["name"]): str(t.get("key") or "")
            for t in tools[:MAX_TOOLS]
            if (only is None or t["name"] in only)
        }
        if not pinned:
            return None
        marker = MARKER + json.dumps({"s": server.id, "k": key, "t": pinned}, ensure_ascii=False)
        return marker, [self.full_name(key, n) for n in pinned]

    @staticmethod
    def full_name(key: str, name: str) -> str:
        return f"{key}__{name}"[:MAX_NAME]

    async def load(
        self, _s: AsyncSession, grant: mcp_gateway.Grant
    ) -> dict[str, mcp_gateway.BuiltinTool]:
        """Narzędzia bramy dla przepustki (``container.mcp_dynamic``)."""
        out: dict[str, mcp_gateway.BuiltinTool] = {}
        for entry in grant.builtins:
            if not entry.startswith(MARKER):
                continue
            try:
                pin = json.loads(entry.removeprefix(MARKER))
                out.update(await self._tools(grant, str(pin["s"]), str(pin["k"]), dict(pin["t"])))
            except DomainError:
                continue
            except Exception:
                log.exception("Narzędzia serwera dodatku nie dały się wczytać")
        return out

    async def _open(self, s: AsyncSession, server_id: str) -> Any:
        server = await s.get(mcp_gateway.McpServer, server_id)
        if server is None or server.transport != mcp_gateway.ADDON:
            raise _denied("Tego serwera MCP już nie ma.")
        if reason := self.addons.blocked_server(server):
            raise _denied(reason)
        return server

    async def _tools(
        self, grant: mcp_gateway.Grant, server_id: str, key: str, pinned: dict[str, str]
    ) -> dict[str, mcp_gateway.BuiltinTool]:
        async with self.sessionmaker() as s:
            server = await self._open(s, server_id)
            actor = await _actor(s, grant)
            addon_id, item_id = self._target(server)
            current = await self._provider(addon_id)["tools"](s, actor, item_id)
        out = {}
        for tool in current:
            name = str(tool["name"])
            if name not in pinned or str(tool.get("key") or "") != pinned[name]:
                continue
            full = self.full_name(key, name)
            out[full] = mcp_gateway.BuiltinTool(
                name=full,
                description=f"[{server.name}] {tool.get('description') or name}",
                input_schema=tool.get("input_schema") or {"type": "object", "properties": {}},
                handler=self._handler(server_id, name, pinned[name]),
                read_only=bool(tool.get("read_only")),
                granted=True,
            )
        return out

    def _handler(self, server_id: str, name: str, pinned: str) -> Any:
        async def call(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
            async with self.sessionmaker() as s:
                server = await self._open(s, server_id)
                server_name = str(server.name)
                actor = await _actor(s, grant)
                addon_id, item_id = self._target(server)
                provider = self._provider(addon_id)
                current = await provider["tools"](s, actor, item_id)
                tool = next((t for t in current if t["name"] == name), None)
                if tool is None or str(tool.get("key") or "") != pinned:
                    raise _denied(
                        "To narzędzie zmieniło się albo nie jest już dla Ciebie dostępne. Sprawdź listę narzędzi "
                        "w nowym przebiegu."
                    )
                run = await s.get(runtime.AgentRun, grant.run_id) if grant.run_id else None
                if run is None:
                    raise _denied("Nie znam przebiegu tego wywołania, więc nic nie uruchomię.")
                mark = runtime.provenance.of_run(run)
                foreign = mark is not None and mark.foreign and not mark.confirmed
                depth = await chain_depth(s, run)
                if not tool.get("read_only"):
                    await self._allow(s, grant, server, name, depth, foreign)
                press = Press(run.id, grant.agent_id, depth)
                token = PRESS.set(press)
                try:
                    value = await provider["call"](
                        AgentCall(s, actor, run.id, foreign), item_id, name, args
                    )
                except DomainError:
                    await self._mark(press)  # komunikat błędu też może nieść treść z zewnątrz
                    raise
                except Exception:
                    log.exception("Narzędzie %s serwera %s nie zadziałało", name, server_name)
                    raise DomainError(
                        "addons.tool",
                        "Narzędzie dodatku nie zadziałało (szczegóły w logu serwera).",
                    ) from None
                finally:
                    PRESS.reset(token)
            await self._keep(press)
            if withheld := await self._mark(press):
                raise _denied(withheld)
            return value

        return call

    async def _keep(self, press: Press) -> None:
        """Pliki od dodatku (np. wygenerowane obrazy) lądują w Bibliotece jak inne pliki agenta. Biblioteka to
        dodatek do wyniku: jej błąd nie psuje narzędzia."""
        if not press.files:
            return
        try:
            async with self.sessionmaker() as s:
                run = await s.get(runtime.AgentRun, press.run_id)
                if run is None:
                    return
                agent = await s.get(agents.Agent, run.agent_id)
                ref = run.conversation_id if run.kind == "chat" else run.context_ref
                with tempfile.TemporaryDirectory() as tmp:
                    for number, (name, data) in enumerate(press.files):
                        path = Path(tmp) / str(number)
                        await asyncio.to_thread(path.write_bytes, data)
                        await library.add_file(
                            s,
                            self.addons.root.parent,
                            path,
                            owner_id=run.owner_id,
                            name=name,
                            source=library.source_of(run.kind),
                            run_id=run.id,
                            source_ref=ref or run.id,
                            agent_id=run.agent_id,
                            agent_name=agent.name if agent else "",
                            origin_path=name,
                        )
                await s.commit()
        except Exception:
            log.exception("Plików od dodatku nie udało się dodać do Biblioteki")

    async def _mark(self, press: Press) -> str:
        """Pochodzenie wyniku trafia na przebieg. Niepusty tekst: wyniku nie wolno oddać agentowi."""
        watch = self.addons.watch()
        withheld = ""
        for found in press.marks:
            if watch is not None:
                withheld = await watch.agent_read(press.run_id, found) or withheld
        return withheld

    async def _allow(
        self,
        s: AsyncSession,
        grant: mcp_gateway.Grant,
        server: Any,
        name: str,
        depth: int,
        foreign: bool,
    ) -> None:
        """Bariery przed działaniem. Próba zostaje w audycie i liczy się do limitów."""
        watch = self.addons.watch()
        if watch is not None and foreign:
            if await watch.blocking():
                raise _denied(
                    "Ten przebieg czytał dane spoza firmy i trwa tryb blokady, więc nic nie uruchamiasz. "
                    "Zrobi to człowiek."
                )
            await watch.agent_call(
                grant.run_id,
                ToolShape(name=name, title=name, service_name=server.name),
                {},
                "mcp",
            )
        limit = int(await settings.get_value(s, settings.MAX_DELEGATION_DEPTH))
        if depth + 1 > limit:
            raise _denied(
                f"Przekroczono maksymalną głębokość łańcucha uruchomień ({limit}). Zakończ i opisz, co zostało."
            )
        async with self._lock:
            rows = audit.AuditLog
            same = (rows.action == ACTION, rows.target_id == server.id)
            used = await s.scalar(
                select(func.count()).select_from(rows).where(*same, rows.run_id == grant.run_id)
            )
            recent = await s.scalar(
                select(func.count()).select_from(rows).where(*same, rows.ts >= utcnow() - WINDOW)
            )
            if (used or 0) >= MAX_PER_RUN or (recent or 0) >= MAX_PER_WINDOW:
                raise _denied("Zbyt wiele uruchomień z tego serwera. Zakończ i poproś człowieka.")
            audit.record(
                s,
                action=ACTION,
                actor_type=audit.ActorType.AGENT,
                actor_id=grant.agent_id,
                run_id=grant.run_id,
                target_type="mcp_server",
                target_id=server.id,
                data={"name": server.name, "tool": name, "on_behalf_of": grant.user_id},
            )
            await s.commit()
