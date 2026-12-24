# SPDX-License-Identifier: LicenseRef-ABPM
"""Foldery użytkownika: hierarchia, normalizacja nazw, usuwanie bez utraty zasobów."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base
from app.core.errors import Conflict, DomainError, NotFound
from modules.identity import access
from modules.identity.models import Folder, Foldered, ResourceGroupShare, ResourceShare
from modules.identity.service import Principal

MAX_NAME = 60
MAX_DEPTH = 5


def normalize_name(name: str) -> str:
    clean = re.sub(r"\s+", " ", name.strip())[:MAX_NAME]
    if not clean:
        raise DomainError("folders.name", "Podaj nazwę folderu.", status_code=422)
    return clean


async def get(s: AsyncSession, p: Principal, folder_id: str) -> Folder:
    folder = await s.get(Folder, folder_id)
    if folder is None or (folder.owner_id != p.user_id and not p.can("user.manage")):
        raise NotFound("folder", folder_id)
    return folder


async def _depth(s: AsyncSession, parent_id: str | None) -> int:
    depth = 0
    while parent_id:
        depth += 1
        parent = await s.get(Folder, parent_id)
        parent_id = parent.parent_id if parent else None
        if depth > MAX_DEPTH + 1:
            break
    return depth


SCOPES = (
    "agents",
    "processes",
    "skills",
    "knowledge",
    "services",
    "credentials",
    "mcp",
    "triggers",
    "objects",
    "pages",
    "forms",
    "guides",
    "library",
    "results",
)


async def create(
    s: AsyncSession, p: Principal, name: str, scope: str, parent_id: str | None = None
) -> Folder:
    if scope not in SCOPES:
        raise DomainError("folders.scope", "Nieznany rodzaj folderu.", status_code=422)
    name = normalize_name(name)
    if parent_id:
        if (await get(s, p, parent_id)).scope != scope:
            raise NotFound("folder", parent_id)  # drzewa różnych rodzajów zasobów są rozłączne
        if await _depth(s, parent_id) >= MAX_DEPTH:
            raise DomainError(
                "folders.depth",
                f"Foldery mogą się zagnieżdżać do {MAX_DEPTH} poziomów.",
                status_code=422,
            )
    same = await s.scalar(
        select(Folder.id).where(
            Folder.owner_id == p.user_id,
            Folder.scope == scope,
            Folder.parent_id == parent_id,
            Folder.name == name,
        )
    )
    if same:
        raise Conflict("folders.exists", "Folder o tej nazwie już istnieje w tym miejscu.")
    folder = Folder(owner_id=p.user_id, parent_id=parent_id, name=name, scope=scope)
    s.add(folder)
    await s.flush()
    return folder


def split_path(path: str) -> list[str]:
    """„A/B/C” (także z ukośnikiem odwrotnym) jako lista nazw; puste człony są pomijane."""
    return [normalize_name(part) for part in re.split(r"[\\/]+", path) if part.strip()]


async def find_path(s: AsyncSession, p: Principal, scope: str, path: str) -> Folder | None:
    """Istniejący folder o ścieżce „A/B/C” w drzewie użytkownika albo ``None`` (nic nie tworzy)."""
    parent: Folder | None = None
    for name in split_path(path):
        parent = await s.scalar(
            select(Folder).where(
                Folder.owner_id == p.user_id,
                Folder.scope == scope,
                Folder.parent_id == (parent.id if parent else None),
                Folder.name == name,
            )
        )
        if parent is None:
            return None
    return parent


async def ensure_path(s: AsyncSession, p: Principal, scope: str, path: str) -> Folder | None:
    """Folder o ścieżce „A/B/C” w drzewie użytkownika; brakujące foldery powstają. Pusta ścieżka = katalog główny."""
    parent: Folder | None = None
    for name in split_path(path):
        found = await s.scalar(
            select(Folder).where(
                Folder.owner_id == p.user_id,
                Folder.scope == scope,
                Folder.parent_id == (parent.id if parent else None),
                Folder.name == name,
            )
        )
        parent = found or await create(s, p, name, scope, parent.id if parent else None)
    return parent


async def _height(s: AsyncSession, folder_id: str) -> int:
    """Głębokość poddrzewa folderu (sam folder = 1)."""
    kids = list(await s.scalars(select(Folder.id).where(Folder.parent_id == folder_id)))
    return 1 + max([await _height(s, k) for k in kids], default=0)


async def update(
    s: AsyncSession,
    p: Principal,
    folder_id: str,
    *,
    name: str | None = None,
    parent_id: str | None = None,
    to_root: bool = False,
) -> Folder:
    """Zmiana nazwy i/albo przeniesienie folderu (``to_root`` — do katalogu głównego). Bez cykli i ponad limit głębokości."""
    folder = await get(s, p, folder_id)
    new_name = normalize_name(name) if name is not None else folder.name
    new_parent = None if to_root else (parent_id if parent_id else folder.parent_id)
    if parent_id and not to_root:
        parent = await get(s, p, parent_id)
        if parent.owner_id != folder.owner_id or parent.scope != folder.scope:
            raise NotFound("folder", parent_id)
        cur: str | None = parent.id
        while cur:  # nie wolno przenieść folderu do własnego potomka (ani do siebie)
            if cur == folder.id:
                raise Conflict(
                    "folders.cycle",
                    "Folder nie może trafić do samego siebie ani do swojego podfolderu.",
                )
            nxt = await s.get(Folder, cur)
            cur = nxt.parent_id if nxt else None
        if await _depth(s, parent.id) + await _height(s, folder.id) > MAX_DEPTH:
            raise DomainError(
                "folders.depth",
                f"Foldery mogą się zagnieżdżać do {MAX_DEPTH} poziomów.",
                status_code=422,
            )
    same = await s.scalar(
        select(Folder.id).where(
            Folder.owner_id == folder.owner_id,
            Folder.scope == folder.scope,
            Folder.parent_id == new_parent,
            Folder.name == new_name,
            Folder.id != folder.id,
        )
    )
    if same:
        raise Conflict("folders.exists", "Folder o tej nazwie już istnieje w tym miejscu.")
    folder.name, folder.parent_id = new_name, new_parent
    await s.flush()
    return folder


async def delete(s: AsyncSession, p: Principal, folder_id: str) -> None:
    """Usuwa folder; podfoldery i zasoby z niego trafiają piętro wyżej (do folderu nadrzędnego albo katalogu głównego).
    Nic poza samym folderem nie ginie. Kolizja nazwy podfolderu w folderze docelowym = 409 (zmień nazwę i ponów)."""
    folder = await get(s, p, folder_id)
    target = folder.parent_id
    children = list(await s.scalars(select(Folder).where(Folder.parent_id == folder.id)))
    taken = set(
        await s.scalars(
            select(Folder.name).where(
                Folder.owner_id == folder.owner_id,
                Folder.parent_id.is_(None) if target is None else Folder.parent_id == target,
            )
        )
    )
    clash = next((c.name for c in children if c.name in taken), None)
    if clash:
        raise Conflict(
            "folders.name_taken",
            f"Folder „{clash}” już istnieje piętro wyżej. Zmień nazwę podfolderu i spróbuj ponownie.",
        )
    for child in children:
        child.parent_id = target
    # zasoby z domieszką ``Foldered`` tego rodzaju (agenci, procesy…) — moduł nie zna ich z nazwy
    for mapper in list(Base.registry.mappers):
        model = mapper.class_
        if issubclass(model, Foldered) and model.folder_scope == folder.scope:
            await s.execute(
                sql_update(model).where(model.folder_id == folder.id).values(folder_id=target)
            )
    await s.execute(sql_delete(ResourceShare).where(ResourceShare.resource_id == folder.id))
    await s.execute(
        sql_delete(ResourceGroupShare).where(ResourceGroupShare.resource_id == folder.id)
    )
    await s.flush()
    await s.delete(folder)


#: foldery z osobistej zawartości (wyniki zadań): widzi je tylko właściciel
PERSONAL_SCOPES = ("results",)


async def list_for(s: AsyncSession, p: Principal, scope: str | None = None) -> list[Folder]:
    stmt = select(Folder).order_by(Folder.name)
    if scope:
        stmt = stmt.where(Folder.scope == scope)
    rows = list(await s.scalars(stmt))
    return [f for f in rows if _listed(p, f)]


def _listed(p: Principal, f: Folder) -> bool:
    if f.scope in PERSONAL_SCOPES:
        return f.owner_id == p.user_id
    return access.can_view(p, f.owner_id, f.visibility, f.id)


def to_dict(f: Folder, p: Principal) -> dict[str, Any]:
    return {
        "id": f.id,
        "name": f.name,
        "parent_id": f.parent_id,
        "owner_id": f.owner_id,
        "scope": f.scope,
        "visibility": f.visibility,
        "editable": access.can_edit(p, f.owner_id),
    }
