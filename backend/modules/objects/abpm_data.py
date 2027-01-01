# SPDX-License-Identifier: LicenseRef-ABPM
"""„Dane z XBPM” dla agentów: narzędzia MCP ``objects_search`` i ``objects_get`` oraz opis obiektów w prompcie.

Agent dostaje je, gdy któryś jego skill ma włączone ``abpm_data`` (wybrane obiekty albo wszystkie). Pola poufne są maskowane.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, mcp_gateway, runtime
from modules.objects import access, external, records, service
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.vectors import VectorIndex, public_data

TOOLS = ("objects_search", "objects_get")
#: ile obiektów zewnętrznych pytać, gdy agent nie wskazał obiektu
MAX_REMOTE = 3


def tools_for(spec: agents.ResolvedAgentSpec) -> list[str]:
    return list(TOOLS) if spec.abpm_data.enabled else []


async def _allowed(
    s: AsyncSession, spec: agents.ResolvedAgentSpec, user_id: str | None
) -> list[ObjectDef]:
    """Obiekty ze skilla, które widzi człowiek uruchamiający agenta: agent nie ma więcej niż on."""
    stmt = select(ObjectDef).where(ObjectDef.published_fields.is_not(None)).order_by(ObjectDef.name)
    if spec.abpm_data.objects:
        stmt = stmt.where(ObjectDef.id.in_(spec.abpm_data.objects))
    viewer = await access.principal(s, user_id)
    return [o for o in await s.scalars(stmt) if access.visible_to(viewer, o)]


async def prompt_for(s: AsyncSession, spec: agents.ResolvedAgentSpec, run_id: str) -> str:
    """Opis dostępnych obiektów (nazwa i etykiety pól) do promptu systemowego."""
    if not spec.abpm_data.enabled:
        return ""
    run = await s.get(runtime.AgentRun, run_id)
    objs = await _allowed(s, spec, run.owner_id if run else None)
    if not objs:
        return ""
    lines = [
        f"- {o.name}: "
        + ", ".join(
            f["label"] + (" (poufne)" if f.get("confidential") else "")
            for f in o.published_fields or []
            if not f.get("hidden")
        )
        for o in objs
    ]
    return (
        "\n\n# Dane z XBPM\nMasz dostęp do rekordów obiektów firmy. Szukaj ich znaczeniowo przez `objects_search` "
        "(pytanie słowami, opcjonalnie nazwa obiektu), a cały rekord pobieraj przez `objects_get`, a procesy uruchomione z rekordem (i stan rekordu przy ich starcie) sprawdzisz przez `record_runs`. Pola poufne są "
        "ukryte jako [POUFNE]. Dostępne obiekty i ich pola:\n" + "\n".join(lines)
    )


async def _spec(s: AsyncSession, grant: mcp_gateway.Grant) -> agents.ResolvedAgentSpec | None:
    if not grant.agent_id:
        return None
    agent = await agents.get(s, grant.agent_id)
    spec = await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))
    return spec if spec.abpm_data.enabled else None


async def accessible_record(
    s: AsyncSession, grant: mcp_gateway.Grant, record_id: str
) -> tuple[ObjectDef, ObjectRecord] | str:
    """Rekord, do którego agent z przepustki ma dostęp (dane z XBPM), albo komunikat dla agenta."""
    spec = await _spec(s, grant)
    if spec is None:
        return "Ten agent nie ma włączonych danych z XBPM."
    allowed = {o.id: o for o in await _allowed(s, spec, grant.user_id)}
    wanted = record_id.strip()
    source = await external.owner_of(s, wanted)
    if source is not None and source.id not in allowed:
        return "Nie ma takiego rekordu albo agent nie ma do niego dostępu."
    rec = await records.find(s, wanted)
    if rec is None or rec.object_id not in allowed:
        return "Nie ma takiego rekordu albo agent nie ma do niego dostępu."
    return allowed[rec.object_id], rec


async def _audit_reads(
    s: AsyncSession, grant: mcp_gateway.Grant, hits: list[tuple[ObjectDef, str]]
) -> None:
    """Ślad odczytu rekordów przez agenta: który agent, z którego przebiegu procesu (``run_id``), kiedy."""
    if not hits or not grant.run_id:
        return
    agent_run = await s.get(runtime.AgentRun, grant.run_id)
    process_run = agent_run.context_ref if agent_run and agent_run.kind == "process" else None
    for obj in {o.id: o for o, _ in hits}.values():
        records.audit_read(
            s,
            obj,
            [rid for o, rid in hits if o.id == obj.id],
            actor_id=grant.agent_id or "",
            run_id=process_run or grant.run_id,
            via="agent",
            agent_run_id=grant.run_id,
        )
    await s.commit()


def _pick(objs: list[ObjectDef], name: str) -> list[ObjectDef]:
    key = name.strip().lower()
    return [o for o in objs if key in (o.id.lower(), o.name.lower(), (o.key or "").lower())]


def builtins(
    sessionmaker: async_sessionmaker[AsyncSession], index: VectorIndex
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def search_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        query = str(args.get("query", "")).strip()
        if not query:
            return "Podaj, czego szukasz (query)."
        async with sessionmaker() as s:
            spec = await _spec(s, grant)
            if spec is None:
                return "Ten agent nie ma włączonych danych z XBPM."
            objs = await _allowed(s, spec, grant.user_id)
            if args.get("object"):
                objs = _pick(objs, str(args["object"]))
                if not objs:
                    return (
                        f"Brak dostępu do obiektu „{args['object']}” albo taki obiekt nie istnieje."
                    )
            try:
                limit = int(args.get("limit", 5))
            except (TypeError, ValueError):
                limit = 5
            limit = max(1, min(limit, 20))
            local = [o for o in objs if not o.external]
            hits = await index.search(s, query, [o.id for o in local], limit) if local else []
            remote = [o for o in objs if o.external]
            # bez wskazanego obiektu najwyżej kilka zapytań do obcych systemów
            for o in remote if args.get("object") else remote[:MAX_REMOTE]:
                try:
                    rows = await external.search_text(s, service.live(o), query, limit)
                except DomainError as exc:
                    if args.get("object"):
                        return exc.message
                    continue
                hits += [
                    {
                        "object": o.name,
                        "object_id": o.id,
                        "record_id": r.id,
                        "score": 1.0,
                        "data": public_data(o, r.data),
                    }
                    for r in rows
                ]
            hits = hits[:limit]
            by_id = {o.id: o for o in objs}
            await _audit_reads(
                s,
                grant,
                [
                    (by_id[str(h["object_id"])], str(h["record_id"]))
                    for h in hits
                    if isinstance(h, dict)
                    and str(h.get("object_id")) in by_id
                    and h.get("record_id")
                ],
            )
        return {"items": hits} if hits else "Nic nie pasuje. Zmień słowa albo wskaż inny obiekt."

    async def get_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        record_id = str(args.get("record_id", "")).strip()
        async with sessionmaker() as s:
            found = await accessible_record(s, grant, record_id)
            if isinstance(found, str):
                return found
            obj, rec = found
            await _audit_reads(s, grant, [(obj, rec.id)])
            return {"object": obj.name, "record_id": rec.id, "data": public_data(obj, rec.data)}

    return {
        "objects_search": mcp_gateway.BuiltinTool(
            name="objects_search",
            description=(
                "Wyszukiwanie znaczeniowe w rekordach obiektów XBPM (np. klienci, zamówienia). Zwraca najbliższe "
                "rekordy z etykietami pól. Pola poufne są ukryte jako [POUFNE]."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Czego szukasz, słowami"},
                    "object": {"type": "string", "description": "Nazwa obiektu (opcjonalnie)"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
            handler=search_tool,
            read_only=True,
        ),
        "objects_get": mcp_gateway.BuiltinTool(
            name="objects_get",
            description="Cały rekord obiektu XBPM po id (z objects_search), z etykietami pól.",
            input_schema={
                "type": "object",
                "properties": {"record_id": {"type": "string"}},
                "required": ["record_id"],
            },
            handler=get_tool,
            read_only=True,
        ),
    }
