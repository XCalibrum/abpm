# SPDX-License-Identifier: LicenseRef-ABPM
"""Zapis dokumentu do indeksu i wyszukiwanie: pełny tekst (FTS5) i wektory łączone rankingiem RRF."""

from __future__ import annotations

import math
import re
from array import array
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from sqlalchemy import bindparam, delete, or_, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from modules.sources.classify import DONE, public, values_of
from modules.sources.connectors import Document
from modules.sources.markdown import content_hash, split_chunks, split_sections
from modules.sources.models import SourceChunk, SourceDocument, SourceSection

FTS_DDL = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS source_fts USING fts5("
    "title, text, chunk_id UNINDEXED, knowledge_id UNINDEXED, "
    "tokenize='unicode61 remove_diacritics 2')"
)
FTS_EXISTS = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'source_fts'"
_WORD = re.compile(r"\w[\w\-.]*\w|\w{2,}", re.UNICODE)
CANDIDATES = 40
RRF_K = 60


@dataclass(frozen=True)
class Viewer:
    """Kto pyta. ``None`` zamiast obiektu = praca systemowa (bez filtra)."""

    user_id: str | None
    roles: frozenset[str] = field(default_factory=frozenset)
    group_ids: frozenset[str] = field(default_factory=frozenset)


def restricted(audience: dict[str, Any]) -> bool:
    return bool(audience.get("users") or audience.get("roles") or audience.get("groups"))


def allowed(audience: dict[str, Any], viewer: Viewer | None, owner_id: str) -> bool:
    """Pusta lista odbiorców = wszyscy. Właściciel źródła widzi zawsze."""
    if viewer is None or not restricted(audience):
        return True
    if viewer.user_id is None:
        return False
    return (
        viewer.user_id == owner_id
        or viewer.user_id in (audience.get("users") or [])
        or bool(viewer.roles & set(audience.get("roles") or []))
        or bool(viewer.group_ids & set(audience.get("groups") or []))
    )


def _sqlite(s: AsyncSession) -> bool:
    return s.get_bind().dialect.name == "sqlite"


async def _ensure_fts(s: AsyncSession) -> None:
    # pytanie do bazy zamiast znacznika w pamięci: wycofana transakcja zabiera też nową tabelę
    conn = await s.connection()
    if not await conn.scalar(text(FTS_EXISTS)):
        await conn.execute(text(FTS_DDL))


def rebuild_search(conn: Connection) -> None:
    """Indeks słów od nowa po przeniesieniu danych do SQLite (``text`` fragmentu to nagłówki, koniec linii, treść)."""
    if conn.dialect.name != "sqlite":
        return
    conn.execute(text(FTS_DDL))
    conn.execute(text("DELETE FROM source_fts"))
    conn.execute(
        text(
            "INSERT INTO source_fts(title, text, chunk_id, knowledge_id) "
            "SELECT substr(text, 1, instr(text, char(10)) - 1), substr(text, instr(text, char(10)) + 1), "
            "id, knowledge_id FROM source_chunks"
        )
    )


async def delete_documents(s: AsyncSession, document_ids: list[str]) -> None:
    if not document_ids:
        return
    chunk_ids = list(
        await s.scalars(select(SourceChunk.id).where(SourceChunk.document_id.in_(document_ids)))
    )
    if chunk_ids and _sqlite(s):
        await _ensure_fts(s)
        await s.execute(
            text("DELETE FROM source_fts WHERE chunk_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": chunk_ids},
        )
    for model in (SourceChunk, SourceSection):
        await s.execute(delete(model).where(model.document_id.in_(document_ids)))
    await s.execute(delete(SourceDocument).where(SourceDocument.id.in_(document_ids)))


async def write_document(
    s: AsyncSession,
    knowledge_id: str,
    item_id: str,
    doc: Document,
) -> bool:
    """Zapisuje dokument. Zwraca ``True``, gdy treść się zmieniła (i została przeliczona)."""
    digest = content_hash(f"{doc.title}\n{doc.text}")
    row = await s.scalar(
        select(SourceDocument).where(
            SourceDocument.item_id == item_id, SourceDocument.external_id == doc.external_id
        )
    )
    changed = row is None or row.content_hash != digest
    if row is None:
        row = SourceDocument(knowledge_id=knowledge_id, item_id=item_id)
        row.external_id = doc.external_id
        row.categories, row.audience = {}, {}
        s.add(row)
    row.title = doc.title[:500] or doc.external_id[:500]
    row.url = doc.url[:2000]
    row.content = doc.text
    row.content_hash = digest
    row.version = doc.version
    row.remote_updated_at = (doc.updated_at or "")[:40] or None
    row.attributes = doc.attributes
    row.fetched_at = utcnow()
    if changed:
        # nowa treść: kategorie do przeliczenia
        row.categories = {k: v for k, v in row.categories.items() if k != DONE}
    await s.flush()
    if changed:
        await _write_sections(s, row)
    return changed


async def _write_sections(s: AsyncSession, row: SourceDocument) -> None:
    old = list(await s.scalars(select(SourceSection).where(SourceSection.document_id == row.id)))
    # poprawki człowieka przechodzą na sekcję o tej samej ścieżce nagłówków albo tej samej treści
    manual_by_path = {tuple(o.heading_path): o for o in old if o.manual}
    manual_by_hash = {o.content_hash: o for o in old if o.manual}
    kept_by_hash = {o.content_hash: o.categories for o in old}
    old_chunks = list(await s.scalars(select(SourceChunk).where(SourceChunk.document_id == row.id)))
    vectors = {c.text: (c.vector, c.model) for c in old_chunks if c.vector is not None}
    if old_chunks and _sqlite(s):
        await _ensure_fts(s)
        await s.execute(
            text("DELETE FROM source_fts WHERE chunk_id IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": [c.id for c in old_chunks]},
        )
    await s.execute(delete(SourceChunk).where(SourceChunk.document_id == row.id))
    await s.execute(delete(SourceSection).where(SourceSection.document_id == row.id))

    for ordinal, section in enumerate(split_sections(row.content)):
        digest = content_hash(section.text)
        manual = manual_by_path.get(tuple(section.heading_path)) or manual_by_hash.get(digest)
        sec = SourceSection(
            document_id=row.id,
            ordinal=ordinal,
            heading_path=section.heading_path,
            anchor=section.anchor,
            text=section.text,
            content_hash=digest,
            categories=manual.categories if manual else kept_by_hash.get(digest, {}),
            manual=manual is not None,
        )
        s.add(sec)
        await s.flush()
        context = " > ".join([row.title, *section.heading_path])
        for number, piece in enumerate(split_chunks(section.text)):
            body = f"{context}\n{piece}"
            vector, model = vectors.get(body, (None, ""))
            chunk = SourceChunk(
                knowledge_id=row.knowledge_id,
                document_id=row.id,
                section_id=sec.id,
                ordinal=number,
                text=body,
                vector=vector,
                model=model,
            )
            s.add(chunk)
            await s.flush()
            if _sqlite(s):
                await _ensure_fts(s)
                await s.execute(
                    text(
                        "INSERT INTO source_fts(title, text, chunk_id, knowledge_id) "
                        "VALUES (:t, :b, :c, :k)"
                    ),
                    {"t": context, "b": piece, "c": chunk.id, "k": row.knowledge_id},
                )


def pack(vector: list[float]) -> bytes:
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return array("f", (v / norm for v in vector)).tobytes()


def dot(query: array[float], blob: bytes) -> float:
    other = array("f")
    other.frombytes(blob)
    if len(other) != len(query):
        return -1.0
    return math.sumprod(query, other)


def fts_query(query: str) -> str:
    """Słowa jako przedrostki połączone OR; identyfikatory (REQ-12) jako całe frazy."""
    words: list[str] = []
    for word in _WORD.findall(query.lower()):
        if any(ch in word for ch in "-._") or any(ch.isdigit() for ch in word):
            words.append(f'"{word}"')
        elif len(word) > 2:
            words.append(f'"{word[:5] if len(word) > 6 else word}"*')
    return " OR ".join(dict.fromkeys(words[:16]))


async def _lexical(s: AsyncSession, knowledge_ids: list[str], query: str) -> list[str]:
    if _sqlite(s):
        match = fts_query(query)
        if not match:
            return []
        await _ensure_fts(s)
        rows = await s.execute(
            text(
                "SELECT chunk_id FROM source_fts WHERE source_fts MATCH :m AND knowledge_id IN :k "
                "ORDER BY bm25(source_fts, 3.0, 1.0) LIMIT :n"
            ).bindparams(bindparam("k", expanding=True)),
            {"m": match, "k": knowledge_ids, "n": CANDIDATES},
        )
        return [r[0] for r in rows]
    # jak w FTS5: długie słowa jako przedrostek (rakiety → rakie), żeby łapać odmiany
    words = [w[:5] if len(w) > 6 else w for w in _WORD.findall(query.lower()) if len(w) > 2][:8]
    if not words:
        return []
    stmt = select(SourceChunk.id).where(
        SourceChunk.knowledge_id.in_(knowledge_ids),
        or_(*(SourceChunk.text.ilike(f"%{w}%") for w in words)),
    )
    return list(await s.scalars(stmt.limit(CANDIDATES)))


async def _semantic(
    s: AsyncSession, knowledge_ids: list[str], vector: list[float], model: str
) -> list[str]:
    query = array("f")
    query.frombytes(pack(vector))
    scored: list[tuple[float, str]] = []
    result = await s.stream(
        select(SourceChunk.id, SourceChunk.vector).where(
            SourceChunk.knowledge_id.in_(knowledge_ids),
            SourceChunk.model == model,
            SourceChunk.vector.is_not(None),
        )
    )
    async for chunk_id, blob in result:
        if blob is not None:
            scored.append((dot(query, blob), chunk_id))
    scored.sort(reverse=True)
    return [chunk_id for _, chunk_id in scored[:CANDIDATES]]


@dataclass(frozen=True)
class Scope:
    """Źródło objęte wyszukiwaniem."""

    id: str
    title: str
    owner_id: str
    audience: dict[str, Any]
    #: wartości kategorii oznaczone jako szum: ``{wymiar: {wartości}}``
    hidden: dict[str, set[str]] = field(default_factory=dict)


def section_url(document: SourceDocument, section: SourceSection) -> str:
    """Adres wprost do sekcji."""
    url = document.url
    if not url.startswith(("http://", "https://")) or not section.heading_path or "#" in url:
        return url
    return f"{url}#{quote(section.anchor)}"


def citation_url(url: str, knowledge_id: str, document_id: str) -> str:
    """Adres do cytowania przez agenta: strona www albo widok dokumentu w XBPM (nigdy ścieżka pliku na serwerze)."""
    if url.startswith(("http://", "https://")):
        return url
    return f"/config/knowledge/{knowledge_id}/documents/{document_id}"


async def search(
    s: AsyncSession,
    scopes: list[Scope],
    queries: list[str],
    *,
    viewer: Viewer | None,
    vectors: list[list[float]] | None = None,
    model: str = "",
    limit: int = 8,
    filters: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Najlepsze sekcje. Treść spoza odbiorców odpada tutaj, zanim trafi gdziekolwiek dalej."""
    by_id = {k.id: k for k in scopes}
    if not by_id:
        return []
    ids = list(by_id)
    rankings = [await _lexical(s, ids, q) for q in queries if q.strip()]
    for vector in vectors or []:
        rankings.append(await _semantic(s, ids, vector, model))
    score: dict[str, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking):
            score[chunk_id] = score.get(chunk_id, 0.0) + 1.0 / (RRF_K + position + 1)
    if not score:
        return []
    rows = (
        await s.execute(
            select(SourceChunk, SourceSection, SourceDocument)
            .join(SourceSection, SourceSection.id == SourceChunk.section_id)
            .join(SourceDocument, SourceDocument.id == SourceChunk.document_id)
            .where(SourceChunk.id.in_(list(score)), SourceChunk.knowledge_id.in_(ids))
        )
    ).all()
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for chunk, section, document in sorted(rows, key=lambda r: -score[r[0].id]):
        scope = by_id[document.knowledge_id]
        audience = document.audience or scope.audience
        if not allowed(audience, viewer, scope.owner_id):
            continue
        categories = {**public(document.categories), **section.categories}
        if any(
            v in values
            for dim, values in scope.hidden.items()
            for v in values_of(categories.get(dim))
        ):
            continue
        if any(
            v.lower() not in [x.lower() for x in values_of(categories.get(k))]
            for k, v in (filters or {}).items()
        ):
            continue
        # ta sama strona bywa pobrana przez kilka pozycji (np. z podstronami i osobno): raz z adresem, raz bez
        keys = {(f"{document.knowledge_id}:{document.external_id}", section.ordinal)}
        if document.url:
            keys.add((document.url, section.ordinal))
        if keys & seen:
            continue
        seen |= keys
        url = section_url(document, section)
        hits.append(
            {
                "document_id": document.id,
                "knowledge_id": document.knowledge_id,
                "section": section.ordinal,
                "source": scope.title,
                "title": document.title,
                "heading": " > ".join(section.heading_path),
                "url": url,
                "text": chunk.text.split("\n", 1)[-1],
                "updated_at": document.remote_updated_at,
                "categories": categories,
                "restricted": restricted(audience),
                "score": round(score[chunk.id], 5),
            }
        )
        if len(hits) >= limit:
            break
    return hits
