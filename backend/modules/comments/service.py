# SPDX-License-Identifier: LicenseRef-ABPM
"""Komentarze do elementów. Dostęp do elementu sprawdza wywołujący (API przez ``sharing``); tu zasady komentarzy:
usuwa i edytuje tylko autor, pusty komentarz jest odrzucany, treść jest oczyszczana."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from modules.comments import sanitize
from modules.comments.models import Comment
from modules.identity import Principal

MAX_BODY = 10_000
MAX_PER_ITEM = 500


def to_dict(c: Comment, actor: Principal | None = None) -> dict[str, Any]:
    return {
        "id": c.id,
        "author_id": c.author_id,
        "author": c.author_name,
        "body": c.body,
        "created_at": c.created_at.isoformat(),
        "edited_at": c.edited_at.isoformat() if c.edited_at else None,
        "mine": actor is not None and c.author_id == actor.user_id,
    }


def _body(raw: str) -> str:
    if len(raw) > MAX_BODY * 3:
        raise _bad("Komentarz jest za długi.")
    html = sanitize.clean(raw)
    if not sanitize.plain(html):
        raise _bad("Napisz treść komentarza.")
    if len(html) > MAX_BODY:
        raise _bad("Komentarz jest za długi.")
    return html


def _bad(message: str) -> ValidationFailed:
    return ValidationFailed(message, [Issue("comment.body", message, "body")])


async def list_comments(
    s: AsyncSession, actor: Principal, kind: str, item_id: str
) -> list[dict[str, Any]]:
    rows = await s.scalars(
        select(Comment)
        .where(Comment.kind == kind, Comment.item_id == item_id)
        .order_by(Comment.created_at, Comment.id)
    )
    return [to_dict(c, actor) for c in rows]


async def count(s: AsyncSession, kind: str, item_id: str) -> int:
    rows = await s.scalars(
        select(Comment.id).where(Comment.kind == kind, Comment.item_id == item_id)
    )
    return len(list(rows))


async def add(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, body: str
) -> dict[str, Any]:
    html = _body(body)
    if await count(s, kind, item_id) >= MAX_PER_ITEM:
        raise _bad("Do elementu dodano już maksymalną liczbę komentarzy.")
    c = Comment(
        kind=kind,
        item_id=item_id,
        author_id=actor.user_id,
        author_name=actor.display_name[:120],
        body=html,
    )
    s.add(c)
    await s.flush()
    return to_dict(c, actor)


async def _own(s: AsyncSession, actor: Principal, kind: str, item_id: str, cid: str) -> Comment:
    c = await s.get(Comment, cid)
    if c is None or c.kind != kind or c.item_id != item_id:
        raise NotFound("komentarz", cid)
    if c.author_id != actor.user_id:
        raise Forbidden()
    return c


async def edit(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, cid: str, body: str
) -> dict[str, Any]:
    c = await _own(s, actor, kind, item_id, cid)
    c.body = _body(body)
    c.edited_at = utcnow()
    await s.flush()
    return to_dict(c, actor)


async def remove(s: AsyncSession, actor: Principal, kind: str, item_id: str, cid: str) -> None:
    c = await _own(s, actor, kind, item_id, cid)
    await s.delete(c)
    await s.flush()


async def export_comments(s: AsyncSession, kind: str, item_id: str) -> list[dict[str, str]]:
    """Komentarze do pliku eksportu (bez identyfikatorów kont: autor jako nazwa, data jako tekst)."""
    rows = await s.scalars(
        select(Comment)
        .where(Comment.kind == kind, Comment.item_id == item_id)
        .order_by(Comment.created_at, Comment.id)
    )
    return [
        {"author": c.author_name, "body": c.body, "created_at": c.created_at.isoformat()}
        for c in rows
    ]


def _imported_author(original: Any, importer: str) -> str:
    name = str(original or "").strip()[:60]
    return (f"{name} (import: {importer})" if name and name != importer else importer)[:120]


async def import_comments(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, items: Any
) -> int:
    """Dodaje komentarze z pliku do nowo utworzonego elementu. Podpis to nazwa z pliku z dopiskiem importującego
    (plik nie podszyje się pod osobę z tej instalacji), a własność komentarza ma importujący."""
    if not isinstance(items, list):
        return 0
    made = 0
    for raw in items[:MAX_PER_ITEM]:
        if not isinstance(raw, dict):
            continue
        try:
            html = _body(str(raw.get("body", "")))
        except ValidationFailed:
            continue
        s.add(
            Comment(
                kind=kind,
                item_id=item_id,
                author_id=actor.user_id,
                author_name=_imported_author(raw.get("author"), actor.display_name),
                body=html,
            )
        )
        made += 1
    await s.flush()
    return made


async def delete_for_item(s: AsyncSession, kind: str, item_id: str) -> None:
    await s.execute(delete(Comment).where(Comment.kind == kind, Comment.item_id == item_id))
