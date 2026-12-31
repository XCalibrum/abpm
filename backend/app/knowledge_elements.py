# SPDX-License-Identifier: LicenseRef-ABPM
"""Elementy XBPM w powiązaniach wiedzy (port ``sources.relations.ELEMENTS``): przebieg procesu, rozmowa, plik
z Biblioteki, rekord obiektu.

Dostęp liczą zasady modułu, z którego pochodzi element, zawsze dla osoby, która pyta. Element bez dostępu i element,
którego nie ma, wyglądają tak samo (brak w wyniku).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.core.text import contains
from modules import engine, harvester, identity, library, objects
from modules.chat import Conversation
from modules.engine import ProcessRun
from modules.identity import Permission, Principal
from modules.runtime import AgentRun
from modules.sources import relations

CHUNK = 500


def _chunks(values: Iterable[str]) -> Iterator[list[str]]:
    ordered = sorted(values)
    for start in range(0, len(ordered), CHUNK):
        yield ordered[start : start + CHUNK]


def _record_name(obj: objects.ObjectDef, rec: objects.ObjectRecord) -> str:
    """Nazwa obiektu i rekordu. Pole poufne zostaje zamaskowane."""
    key = objects.records.title_key(obj)
    value = objects.records.masked(obj, rec.data).get(key) if key else None
    return f"{obj.name}: {str(value or rec.id)[:200]}"


class KnowledgeElements:
    async def resolve(
        self, s: AsyncSession, user_id: str, wanted: dict[str, set[str]]
    ) -> relations.Elements:
        user = await s.get(identity.User, user_id)
        if user is None:
            return {}
        p = await identity.service.principal_for(s, user)
        out: relations.Elements = {}
        for kind, ids in wanted.items():
            for part in _chunks(ids):
                if kind == "process_run":
                    await self._runs(s, p, part, out)
                elif kind == "conversation":
                    await self._conversations(s, p, part, out)
                elif kind == "library_file":
                    await self._files(s, p, part, out)
            if kind == "record":
                await self._records(s, p, ids, out)
        return out

    async def _runs(
        self, s: AsyncSession, p: Principal, ids: list[str], out: relations.Elements
    ) -> None:
        stmt = select(ProcessRun.id, ProcessRun.name).where(
            ProcessRun.id.in_(ids), ProcessRun.world_id.is_(None)
        )
        if (clause := engine.visibility.visible_clause(p)) is not None:
            stmt = stmt.where(clause)
        for run_id, name in await s.execute(stmt):
            out["process_run", run_id] = relations.Element(name, f"/runs/{run_id}")

    async def _conversations(
        self, s: AsyncSession, p: Principal, ids: list[str], out: relations.Elements
    ) -> None:
        stmt = select(Conversation).where(
            Conversation.id.in_(ids), Conversation.owner_id == p.user_id
        )
        for c in await s.scalars(stmt):
            out["conversation", c.id] = relations.Element(
                c.title, f"/agents/{c.agent_id}/chat/{c.id}"
            )

    async def _files(
        self, s: AsyncSession, p: Principal, ids: list[str], out: relations.Elements
    ) -> None:
        if not p.can(Permission.LIBRARY_VIEW):
            return
        for row in await library.visible_by_ids(s, p, ids):
            out["library_file", row.id] = relations.Element(row.name, f"/library/{row.id}")

    async def _records(
        self, s: AsyncSession, p: Principal, ids: set[str], out: relations.Elements
    ) -> None:
        if not p.can(Permission.RECORD_VIEW):
            return
        by_object: dict[str, set[str]] = {}
        for value in ids:
            object_id, _, record_id = value.partition("/")
            if record_id:
                by_object.setdefault(object_id, set()).add(record_id)
        for object_id, record_ids in by_object.items():
            try:
                await objects.access.load(s, p, object_id)
                obj = await objects.get_live(s, object_id)
            except DomainError:  # usunięty albo nieopublikowany obiekt
                continue
            for part in _chunks(record_ids):
                stmt = select(objects.ObjectRecord).where(
                    objects.ObjectRecord.object_id == object_id,
                    objects.ObjectRecord.id.in_(part),
                    objects.ObjectRecord.deleted_at.is_(None),
                )
                for rec in await s.scalars(stmt):
                    url = f"/config/objects/{object_id}/data/{rec.id}"
                    out["record", f"{object_id}/{rec.id}"] = relations.Element(
                        _record_name(obj, rec), url
                    )

    async def page(
        self,
        s: AsyncSession,
        p: Principal,
        kind: str,
        q: str,
        object_id: str,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Strona elementów do wyboru: ``id`` (wartość powiązania), ``title`` i ``detail``."""
        if kind == "process_run":
            rows, total = await engine.list_runs(s, query=q, limit=limit, offset=offset, viewer=p)
            return [
                {"id": r["id"], "title": r["name"], "detail": r["created_at"]} for r in rows
            ], total
        if kind == "conversation":
            stmt = select(Conversation).where(Conversation.owner_id == p.user_id)
            if q.strip():
                stmt = stmt.where(contains(Conversation.title, q))
            total = int(await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
            stmt = stmt.order_by(Conversation.updated_at.desc(), Conversation.id)
            return [
                {"id": c.id, "title": c.title, "detail": c.updated_at.isoformat()}
                for c in await s.scalars(stmt.limit(limit).offset(offset))
            ], total
        if kind == "library_file":
            if not p.can(Permission.LIBRARY_VIEW):
                return [], 0
            files, total = await library.search(s, p, q=q, scope="all", limit=limit, offset=offset)
            return [
                {"id": f.id, "title": f.name, "detail": f.created_at.isoformat()} for f in files
            ], total
        if not p.can(Permission.RECORD_VIEW):
            return [], 0
        if kind == "object":
            found, total = await objects.search(s, q, limit, offset, viewer=p)
            return [{"id": o.id, "title": o.name, "detail": o.key} for o in found], total
        if not object_id:
            return [], 0
        await objects.access.load(s, p, object_id)
        obj = await objects.get_live(s, object_id)
        key = objects.records.title_key(obj)
        filters = (
            [objects.Filter(field=key, op="contains", value=q.strip())]
            if q.strip() and key
            else None
        )
        records, total = await objects.records.query_records(
            s, obj, filters=filters, limit=limit, offset=offset
        )
        return [
            {
                "id": f"{object_id}/{r.id}",
                "title": _record_name(obj, r),
                "detail": r.created_at.isoformat(),
            }
            for r in records
        ], total

    async def work_runs(self, s: AsyncSession, p: Principal, process_run_id: str) -> list[str]:
        """Uruchomienia agentów z przebiegu procesu (z gałęziami i delegacjami). Cudzy przebieg to 404."""
        run = await s.get(ProcessRun, process_run_id)
        if run is None:
            raise NotFound("przebieg procesu", process_run_id)
        await engine.visibility.ensure(s, p, run)
        family = await harvester.process_family(s, run.id)
        agents: list[str] = []
        for part in _chunks(family):
            agents += list(
                await s.scalars(select(AgentRun.id).where(AgentRun.context_ref.in_(part)))
            )
        return await harvester.with_children(s, agents)
