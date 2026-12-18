# SPDX-License-Identifier: LicenseRef-ABPM
"""Pozycje menu, które przewodnik potrafi wskazać: model, folder i adres ekranu w aplikacji."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.text import contains
from modules import (
    agents,
    credentials,
    form_library,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    triggers,
)
from modules.identity import Folder, Principal, access


@dataclass(frozen=True)
class Target:
    key: str
    model: Any
    label_key: str
    #: ekran listy w aplikacji (cel kroku „Utwórz”)
    route: str
    #: ekran elementu (cel kroku „Zweryfikuj”); ``{id}`` to identyfikator
    item_route: str
    name_attr: str = "name"


_ALL = (
    Target("processes", processes.Process, "nav.processes", "/processes", "/processes/{id}"),
    Target("agents", agents.Agent, "nav.agents", "/agents", "/agents/{id}"),
    Target("forms", form_library.FormTemplate, "nav.forms", "/forms", "/forms/{id}"),
    Target("skills", agents.LibrarySkill, "nav.skills", "/config/skills", "/config/skills/{id}"),
    Target(
        "knowledge",
        agents.LibraryKnowledge,
        "nav.knowledge",
        "/config/knowledge",
        "/config/knowledge/{id}",
        "title",
    ),
    Target(
        "services", services.Service, "nav.services", "/config/services", "/config/services/{id}"
    ),
    Target(
        "credentials",
        credentials.Credential,
        "nav.credentials",
        "/config/credentials",
        "/config/credentials/{id}",
    ),
    Target("mcp", mcp_gateway.McpServer, "nav.mcp", "/config/mcp", "/config/mcp/{id}"),
    Target(
        "triggers",
        triggers.TriggerService,
        "nav.triggers",
        "/config/triggers",
        "/config/triggers/{id}",
    ),
    Target("pages", pages.Page, "nav.pages_config", "/config/pages", "/config/pages/{id}"),
    Target("objects", objects.ObjectDef, "nav.objects", "/config/objects", "/config/objects/{id}"),
)
TARGETS: dict[str, Target] = {t.key: t for t in _ALL}


def target_of(key: str) -> Target | None:
    return TARGETS.get(key)


def catalog() -> list[dict[str, str]]:
    return [{"key": t.key, "label_key": t.label_key, "route": t.route} for t in _ALL]


def _name(t: Target, row: Any) -> str:
    return str(getattr(row, t.name_attr))


def _visible(stmt: Any, t: Target, me: Principal) -> Any:
    if hasattr(t.model, "visibility"):
        clause = access.visible_clause(t.model, me)
        if clause is not None:
            stmt = stmt.where(clause)
    return stmt


async def browse(
    s: AsyncSession,
    me: Principal,
    t: Target,
    *,
    folder_id: str | None,
    q: str,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Jedna strona wyboru elementu: foldery bieżącego poziomu (bez szukania) i elementy. Z ``q`` szuka we wszystkich."""
    label = getattr(t.model, t.name_attr)
    stmt = _visible(select(t.model), t, me).order_by(func.lower(label))
    here = None if folder_id in (None, "", "root") else folder_id
    folders: list[dict[str, Any]] = []
    path: list[dict[str, str]] = []
    if q.strip():
        stmt = stmt.where(contains(label, q))
    elif hasattr(t.model, "folder_id"):
        stmt = stmt.where(t.model.folder_id == here if here else t.model.folder_id.is_(None))
        scope = getattr(t.model, "folder_scope", None) or t.key
        fstmt = select(Folder).where(Folder.scope == scope).order_by(func.lower(Folder.name))
        if not me.can("user.manage"):
            fstmt = fstmt.where(Folder.owner_id == me.user_id)
        every = list(await s.scalars(fstmt))
        folders = [{"id": f.id, "name": f.name} for f in every if (f.parent_id or None) == here]
        by_id = {f.id: f for f in every}
        cursor = by_id.get(here) if here else None
        while cursor is not None and len(path) < 10:
            path.insert(0, {"id": cursor.id, "name": cursor.name})
            cursor = by_id.get(cursor.parent_id) if cursor.parent_id else None
    total = int(await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(await s.scalars(stmt.limit(limit).offset(offset)))
    return {
        "folders": folders if offset == 0 else [],
        "path": path,
        "items": [{"id": r.id, "name": _name(t, r)} for r in rows],
        "total": total,
    }


async def name_of(s: AsyncSession, key: str, item_id: str) -> str | None:
    """Aktualna nazwa elementu albo ``None``, gdy go nie ma."""
    t = TARGETS.get(key)
    row = await s.get(t.model, item_id) if t else None
    return None if row is None or t is None else _name(t, row)


async def id_by_name(s: AsyncSession, me: Principal, key: str, name: str) -> str | None:
    """Element o tej nazwie, który użytkownik widzi (do importu przewodnika)."""
    t = TARGETS.get(key)
    if t is None or not name:
        return None
    stmt = _visible(select(t.model.id), t, me).where(getattr(t.model, t.name_attr) == name)
    return (await s.scalars(stmt.limit(1))).first()


async def _object(s: AsyncSession, object_id: str) -> Any:
    return await s.get(objects.ObjectDef, object_id)


def _label(obj: Any, rec: Any) -> str:
    key = objects.records.title_key(obj)
    return str((rec.data.get(key) if key else None) or rec.id)


async def record_label(s: AsyncSession, object_id: str, record_id: str) -> str | None:
    """Nazwa rekordu (pierwsze pole tekstowe obiektu) albo ``None``, gdy go nie ma."""
    obj = await _object(s, object_id)
    rec = await s.get(objects.ObjectRecord, record_id)
    if obj is None or rec is None or rec.object_id != object_id or rec.deleted_at is not None:
        return None
    return _label(obj, rec)


async def browse_records(
    s: AsyncSession, object_id: str, *, q: str, limit: int, offset: int
) -> dict[str, Any] | None:
    """Rekordy obiektu do wyboru w oknie: najnowsze najpierw, szukanie po pierwszym polu tekstowym."""
    obj = await _object(s, object_id)
    if obj is None:
        return None
    key = objects.records.title_key(obj)
    filters = (
        [objects.Filter(field=key, op="contains", value=q.strip())] if q.strip() and key else None
    )
    rows, total = await objects.records.query_records(
        s, obj, filters=filters, sort="updated_at", desc=True, limit=limit, offset=offset
    )
    return {
        "folders": [],
        "path": [],
        "items": [{"id": r.id, "name": _label(obj, r)} for r in rows],
        "total": total,
    }
