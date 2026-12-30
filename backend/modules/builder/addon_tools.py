# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego z dodatków (``router.agent_tools``), np. piloty XBPM Pilot.

Dodatek podaje tylko opis narzędzia i funkcję. Wszystko, czego nie wolno mu pominąć, robi platforma: człowiek
z przepustki, informacja o obcych danych w przebiegu, strażnik własności rozmowy przewodnika, usuwanie tylko
w tej rozmowie, limit zapisów i audyt. Nazwa dla agenta to ``builder_<dodatek>_<nazwa>``, więc bariera (A46)
traktuje zapisy jak inne narzędzia Budowniczego (każdy argument steruje).

``router.agent_tools = {"scopes": ["pages"], "tools": [{...}]}``. Narzędzie dostaje agent, którego skille dają
któryś z ``scopes``. Pola narzędzia: ``name``, ``description``, ``input_schema``, ``run`` (``async run(call, args)``,
``call``: ``session``, ``actor``, ``foreign``), opcjonalnie ``effect`` (``create``, ``update`` albo ``delete``; bez
niego narzędzie jest odczytem), ``id_arg`` (domyślnie ``id``) i ``link`` (np. ``/addons/pilot/{}``). Utworzenie
oddaje słownik z ``id`` i ``name``.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway, runtime
from modules.agents import ResolvedAgentSpec
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota
from modules.builder.service import is_guide
from modules.builder.targets import require_session

log = logging.getLogger(__name__)

PREFIX = "builder_"
EFFECTS = ("", "create", "update", "delete")

#: zainstalowane dodatki z narzędziami: ``(id dodatku, router.agent_tools)``
Catalog = Callable[[], list[tuple[str, dict[str, Any]]]]


@dataclass(frozen=True)
class AgentCall:
    """To, co dodatek dostaje o wywołaniu."""

    session: AsyncSession
    #: człowiek, który uruchomił agenta (agent nigdy nie ma więcej niż on)
    actor: identity.Principal
    #: przebieg przeczytał dane spoza firmy, których człowiek nie potwierdził
    foreign: bool


@dataclass(frozen=True)
class _Tool:
    addon_id: str
    name: str
    scopes: frozenset[str]
    description: str
    input_schema: dict[str, Any]
    run: Callable[[AgentCall, dict[str, Any]], Awaitable[Any]]
    effect: str
    id_arg: str
    link: str


def _declared(catalog: Catalog) -> Iterator[_Tool]:
    for addon_id, declared in catalog():
        try:
            scopes = frozenset(str(x) for x in declared["scopes"])
            for item in declared["tools"]:
                effect = str(item.get("effect") or "")
                if effect not in EFFECTS:
                    raise ValueError(effect)
                yield _Tool(
                    addon_id=addon_id,
                    name=f"{PREFIX}{addon_id.replace('-', '_')}_{item['name']}",
                    scopes=scopes,
                    description=str(item["description"]),
                    input_schema=dict(item["input_schema"]),
                    run=item["run"],
                    effect=effect,
                    id_arg=str(item.get("id_arg") or "id"),
                    link=str(item.get("link") or ""),
                )
        except (KeyError, TypeError, ValueError, AttributeError):
            log.warning("Dodatek %s ma błędny opis narzędzi", addon_id, exc_info=True)


def names_for(spec: ResolvedAgentSpec, catalog: Catalog) -> list[str]:
    """Usuwanie dostaje tylko agent w trybie przewodnika, jak narzędzia ``builder_delete_*``."""
    if not spec.builder:
        return []
    return [
        t.name
        for t in _declared(catalog)
        if t.scopes & set(spec.builder) and (t.effect != "delete" or is_guide(spec))
    ]


async def _is_foreign(s: AsyncSession, run_id: str | None) -> bool:
    """Bez przebiegu nie znamy pochodzenia, więc liczy się jako obce."""
    run = await s.get(runtime.AgentRun, run_id) if run_id else None
    if run is None:
        return True
    mark = runtime.provenance.of_run(run)
    return mark is not None and mark.foreign and not mark.confirmed


def _builtin(
    tool: _Tool, sessionmaker: async_sessionmaker[AsyncSession]
) -> mcp_gateway.BuiltinTool:
    resource = f"addon:{tool.addon_id}"[:20]
    target = f"addon:{tool.addon_id}"[:40]

    async def call(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant)
            item_id = ""
            if tool.effect in ("update", "delete"):
                value = args.get(tool.id_arg)
                if not isinstance(value, str) or not value or len(value) > 36:
                    raise DomainError("builder.bad_args", f"Podaj „{tool.id_arg}” (tekst).")
                item_id = value
                if tool.effect == "delete" and await session.conversation_of(s, grant) is None:
                    raise DomainError(
                        "builder.no_session",
                        "Usuwanie działa tylko w rozmowie z agentem w trybie przewodnika.",
                    )
                link = tool.link.replace("{}", item_id)
                await session.require_owned(s, grant, resource, item_id, link)
            if tool.effect:
                await ensure_quota(s, grant)
            try:
                # usunięcie zatwierdzone przez człowieka nie jest już działaniem z obcych danych
                foreign = grant.id != mcp_gateway.DECIDED_GRANT and await _is_foreign(
                    s, grant.run_id
                )
                result = await tool.run(AgentCall(s, actor, foreign), args)
                if tool.effect == "create":
                    item_id = str(result["id"])
            except DomainError:
                raise
            except Exception:
                log.exception("Narzędzie %s nie zadziałało", tool.name)
                raise DomainError(
                    "addons.tool", "Narzędzie dodatku nie zadziałało (szczegóły w logu serwera)."
                ) from None
            if tool.effect:
                audit_write(
                    s,
                    grant,
                    f"builder.{tool.addon_id}.{tool.effect}"[:80],
                    target,
                    item_id,
                    addon=tool.addon_id,
                )
                if tool.effect == "create":
                    title = str(result.get("name") or item_id)
                    link = tool.link.replace("{}", item_id)
                    await session.register(s, grant, resource, item_id, title, link)
                if tool.effect == "delete":
                    await session.mark_deleted(s, grant, resource, item_id)
                await s.commit()
            return result

    async def describe(grant: mcp_gateway.Grant, args: dict[str, Any]) -> tuple[str, str]:
        value = args.get(tool.id_arg)
        if not isinstance(value, str) or not value or len(value) > 36:
            raise DomainError("builder.bad_args", f"Podaj „{tool.id_arg}” (tekst).")
        async with sessionmaker() as s:
            await actor_for(s, grant)
            await require_session(s, grant, "Usuwanie")
            await session.require_owned(s, grant, resource, value, tool.link.replace("{}", value))
        return f"dodatek {tool.addon_id}: {tool.name} ({value})"[:200], ""

    return mcp_gateway.BuiltinTool(
        name=tool.name,
        description=tool.description,
        input_schema=tool.input_schema,
        handler=call,
        read_only=not tool.effect,
        destructive=tool.effect == "delete",
        describe=describe if tool.effect == "delete" else None,
    )


def connect(
    runs: runtime.RunManager,
    dynamic: list[Any],
    static: dict[str, mcp_gateway.BuiltinTool],
    sessionmaker: async_sessionmaker[AsyncSession],
    catalog: Catalog,
) -> None:
    """Dokłada narzędzia dodatków do przebiegów i bramy MCP. Nazwy wbudowanych mają pierwszeństwo."""

    def names(spec: ResolvedAgentSpec) -> list[str]:
        return [n for n in names_for(spec, catalog) if n not in static]

    async def load(
        _s: AsyncSession, grant: mcp_gateway.Grant
    ) -> dict[str, mcp_gateway.BuiltinTool]:
        wanted = {n for n in grant.builtins if n.startswith(PREFIX) and n not in static}
        if not wanted:
            return {}
        return {t.name: _builtin(t, sessionmaker) for t in _declared(catalog) if t.name in wanted}

    runs.builtin_providers.append(names)
    dynamic.append(load)
