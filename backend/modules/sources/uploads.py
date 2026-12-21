# SPDX-License-Identifier: LicenseRef-ABPM
"""Pliki wgrane do źródła wiedzy rodzaju ``files``: dodanie, wersje, podmiana, opis, usunięcie i konektor indeksu.

Bajty każdej wersji leżą w ``knowledge_file_versions`` i znikają razem ze źródłem (kaskada). Tekst wyciąga
``extract`` przy wgraniu, indeks czyta go konektorem ``FilesConnector`` jak każde inne źródło.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules import agents, audit, files
from modules.identity import Principal
from modules.sources.connectors import DocRef, Document, Source, SourceError
from modules.sources.extract import (
    CONTENT_TYPES,
    GROUP_OF,
    GROUPS,
    Extracted,
    ExtractError,
    extract,
    sniff,
)
from modules.sources.models import KnowledgeFile, KnowledgeFileVersion, SourceItem

#: ile wersji jednego pliku trzymamy (najstarsze znikają)
MAX_VERSIONS = 10
#: plików w jednym źródle
MAX_FILES = 1000
#: górna granica ustawienia rozmiaru (MB)
HARD_LIMIT_MB = 100
DEFAULT_LIMIT_MB = 20
#: tekst pliku zwracany w podglądzie
PREVIEW_CHARS = 200_000
#: obraz przekazywany agentowi do obejrzenia
MAX_IMAGE_FOR_AGENT = 5 * 1024 * 1024
#: ref jedynej pozycji źródła z plikami
FILES_REF = "files"

GROUP_LABELS = {
    "pdf": "PDF",
    "docx": "DOCX",
    "doc": "DOC",
    "image": "obrazy (PNG, JPG, WEBP, GIF, BMP)",
    "text": "pliki tekstowe (TXT, MD, CSV, JSON)",
}


def limits(config: dict[str, Any]) -> dict[str, Any]:
    """Limity źródła: rozmiar w MB i przyjmowane grupy typów."""
    mb = int(config.get("max_file_mb") or DEFAULT_LIMIT_MB)
    types = [t for t in config.get("file_types") or GROUPS if t in GROUPS]
    return {"max_file_mb": max(1, min(mb, HARD_LIMIT_MB)), "file_types": types}


def _fail(message: str, path: str = "file", code: str = "sources.file") -> ValidationFailed:
    return ValidationFailed(message, [Issue(code, message, path)])


def _ensure_files(knowledge: agents.LibraryKnowledge) -> None:
    if knowledge.kind != "files":
        raise ValidationFailed(
            "To źródło nie przyjmuje plików.",
            [Issue("sources.kind", "Pliki wgrywa się do źródła rodzaju „Pliki”.", "kind")],
        )


def check(knowledge: agents.LibraryKnowledge, name: str, data: bytes) -> tuple[str, str, Extracted]:
    """Sprawdza plik (rozmiar, typ po zawartości) i wyciąga tekst. Zwraca rodzaj, typ zawartości i wynik."""
    rules = limits(knowledge.config or {})
    if not data:
        raise _fail(f"{name}: plik jest pusty.")
    if len(data) > rules["max_file_mb"] * 1024 * 1024:
        raise _fail(
            f"{name}: plik jest zbyt duży. To źródło przyjmuje pliki do {rules['max_file_mb']} MB.",
            code="sources.file_too_large",
        )
    kind = sniff(data, name)
    if kind is None:
        raise _fail(
            f"{name}: nie rozpoznano rodzaju pliku. Obsługiwane są PDF, DOCX, DOC, obrazy i pliki tekstowe.",
            code="sources.file_type",
        )
    if GROUP_OF[kind] not in rules["file_types"]:
        allowed = ", ".join(GROUP_LABELS[g] for g in rules["file_types"]) or "żadne"
        raise _fail(
            f"{name}: ten rodzaj pliku jest wyłączony w źródle. Dozwolone: {allowed}.",
            code="sources.file_type",
        )
    try:
        result = extract(kind, data)
    except ExtractError as exc:
        raise _fail(f"{name}: {exc.message}", code="sources.file_read") from exc
    return kind, CONTENT_TYPES[kind], result


def _apply(row: KnowledgeFile, version: KnowledgeFileVersion, result: Extracted) -> None:
    row.name, row.kind, row.content_type, row.size = (
        version.name,
        version.kind,
        version.content_type,
        version.size,
    )
    row.version, row.version_id = version.number, version.id
    row.text, row.warning = result.text, result.warning
    row.pages, row.width, row.height = result.pages, result.width, result.height


def _version(
    file_id: str, number: int, name: str, kind: str, ctype: str, data: bytes, who: str
) -> KnowledgeFileVersion:
    return KnowledgeFileVersion(
        file_id=file_id,
        number=number,
        name=name,
        kind=kind,
        content_type=ctype,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
        created_by=who[:80],
    )


def _name(name: str, ctype: str) -> str:
    return files.safe_name(name or "plik", ctype)[:300]


async def mark_changed(s: AsyncSession, knowledge_id: str) -> str | None:
    """Pozycja plików do ponownego zaindeksowania. Zwraca jej id (do synchronizacji od razu)."""
    row = await s.scalar(
        select(SourceItem).where(
            SourceItem.knowledge_id == knowledge_id, SourceItem.ref == FILES_REF
        )
    )
    if row is None:
        row = SourceItem(knowledge_id=knowledge_id, ref=FILES_REF, implicit=True)
        s.add(row)
        await s.flush()
    row.checked_at, row.next_check_at = None, None
    return row.id


def _audit(
    s: AsyncSession, actor: Principal, action: str, knowledge_id: str, data: dict[str, Any]
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="knowledge",
        target_id=knowledge_id,
        data=data,
    )


async def add(
    s: AsyncSession,
    actor: Principal,
    knowledge: agents.LibraryKnowledge,
    name: str,
    data: bytes,
) -> KnowledgeFile:
    _ensure_files(knowledge)
    count = await s.scalar(
        select(func.count())
        .select_from(KnowledgeFile)
        .where(KnowledgeFile.knowledge_id == knowledge.id)
    )
    if int(count or 0) >= MAX_FILES:
        raise Conflict("sources.too_many", f"Źródło może mieć najwyżej {MAX_FILES} plików.")
    kind, ctype, result = await asyncio.to_thread(check, knowledge, name, data)
    clean = _name(name, ctype)
    row = KnowledgeFile(
        knowledge_id=knowledge.id,
        name=clean,
        kind=kind,
        content_type=ctype,
        size=len(data),
        version=1,
        version_id="",
        created_by=actor.user_id[:80],
        updated_by=actor.user_id[:80],
    )
    s.add(row)
    await s.flush()
    version = _version(row.id, 1, clean, kind, ctype, data, actor.user_id)
    s.add(version)
    await s.flush()
    _apply(row, version, result)
    await mark_changed(s, knowledge.id)
    _audit(s, actor, "knowledge.file_add", knowledge.id, {"file": clean, "size": len(data)})
    return row


async def get(s: AsyncSession, knowledge_id: str, file_id: str) -> KnowledgeFile:
    row = await s.get(KnowledgeFile, file_id)
    if row is None or row.knowledge_id != knowledge_id:
        raise NotFound("plik", file_id)
    return row


async def _prune(s: AsyncSession, file_id: str) -> None:
    ids = list(
        await s.scalars(
            select(KnowledgeFileVersion.id)
            .where(KnowledgeFileVersion.file_id == file_id)
            .order_by(KnowledgeFileVersion.number.desc())
            .offset(MAX_VERSIONS)
        )
    )
    if ids:
        await s.execute(delete(KnowledgeFileVersion).where(KnowledgeFileVersion.id.in_(ids)))


async def replace(
    s: AsyncSession,
    actor: Principal,
    knowledge: agents.LibraryKnowledge,
    file_id: str,
    name: str,
    data: bytes,
) -> KnowledgeFile:
    """Nowa wersja pliku. Poprzednie zostają do pobrania i przywrócenia."""
    _ensure_files(knowledge)
    row = await get(s, knowledge.id, file_id)
    kind, ctype, result = await asyncio.to_thread(check, knowledge, name, data)
    clean = _name(name, ctype)
    version = _version(row.id, row.version + 1, clean, kind, ctype, data, actor.user_id)
    s.add(version)
    await s.flush()
    _apply(row, version, result)
    row.updated_by = actor.user_id[:80]
    await _prune(s, row.id)
    await mark_changed(s, knowledge.id)
    _audit(
        s,
        actor,
        "knowledge.file_replace",
        knowledge.id,
        {"file": clean, "version": version.number, "size": len(data)},
    )
    return row


async def restore(
    s: AsyncSession,
    actor: Principal,
    knowledge: agents.LibraryKnowledge,
    file_id: str,
    version_id: str,
) -> KnowledgeFile:
    """Przywraca starszą wersję jako nową (historia się nie gubi)."""
    row = await get(s, knowledge.id, file_id)
    old = await s.get(KnowledgeFileVersion, version_id)
    if old is None or old.file_id != row.id:
        raise NotFound("wersja pliku", version_id)
    await s.refresh(old, ["data"])
    try:
        result = await asyncio.to_thread(extract, old.kind, old.data)
    except ExtractError as exc:
        raise _fail(exc.message, code="sources.file_read") from exc
    version = _version(
        row.id, row.version + 1, old.name, old.kind, old.content_type, old.data, actor.user_id
    )
    s.add(version)
    await s.flush()
    _apply(row, version, result)
    row.updated_by = actor.user_id[:80]
    await _prune(s, row.id)
    await mark_changed(s, knowledge.id)
    _audit(
        s,
        actor,
        "knowledge.file_restore",
        knowledge.id,
        {"file": row.name, "from": old.number, "version": version.number},
    )
    return row


async def update(
    s: AsyncSession,
    actor: Principal,
    knowledge: agents.LibraryKnowledge,
    file_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
) -> KnowledgeFile:
    row = await get(s, knowledge.id, file_id)
    if name is not None:
        if not name.strip():
            raise _fail("Podaj nazwę pliku.", "name")
        row.name = _name(name.strip(), row.content_type)
    if description is not None:
        row.description = description.strip()[:5000]
    row.updated_by = actor.user_id[:80]
    await mark_changed(s, knowledge.id)
    _audit(s, actor, "knowledge.file_update", knowledge.id, {"file": row.name})
    return row


async def remove(
    s: AsyncSession, actor: Principal, knowledge: agents.LibraryKnowledge, file_id: str
) -> None:
    row = await get(s, knowledge.id, file_id)
    await s.execute(delete(KnowledgeFileVersion).where(KnowledgeFileVersion.file_id == row.id))
    await s.delete(row)
    await mark_changed(s, knowledge.id)
    _audit(s, actor, "knowledge.file_remove", knowledge.id, {"file": row.name})


async def page(
    s: AsyncSession, knowledge_id: str, q: str = "", limit: int = 25, offset: int = 0
) -> tuple[list[KnowledgeFile], int]:
    stmt = select(KnowledgeFile).where(KnowledgeFile.knowledge_id == knowledge_id)
    if needle := q.strip().lower()[:200]:
        stmt = stmt.where(func.lower(KnowledgeFile.name).contains(needle, autoescape=True))
    total = await s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await s.scalars(
        stmt.order_by(func.lower(KnowledgeFile.name), KnowledgeFile.id).limit(limit).offset(offset)
    )
    return list(rows), int(total or 0)


async def versions(s: AsyncSession, file_id: str) -> list[KnowledgeFileVersion]:
    rows = await s.scalars(
        select(KnowledgeFileVersion)
        .where(KnowledgeFileVersion.file_id == file_id)
        .order_by(KnowledgeFileVersion.number.desc())
    )
    return list(rows)


async def content(
    s: AsyncSession, row: KnowledgeFile, version_id: str | None = None
) -> KnowledgeFileVersion:
    """Wersja z bajtami: wskazana albo bieżąca."""
    wanted = version_id or row.version_id
    version = await s.get(KnowledgeFileVersion, wanted)
    if version is None or version.file_id != row.id:
        raise NotFound("wersja pliku", wanted)
    await s.refresh(version, ["data"])
    return version


def file_out(row: KnowledgeFile) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "kind": row.kind,
        "group": GROUP_OF.get(row.kind, ""),
        "content_type": row.content_type,
        "size": row.size,
        "version": row.version,
        "description": row.description,
        "warning": row.warning,
        "has_text": bool(row.text.strip()),
        "pages": row.pages,
        "width": row.width,
        "height": row.height,
        "inline": row.content_type in files.INLINE_TYPES,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def version_out(v: KnowledgeFileVersion, current: str) -> dict[str, Any]:
    return {
        "id": v.id,
        "number": v.number,
        "name": v.name,
        "kind": v.kind,
        "size": v.size,
        "current": v.id == current,
        "created_by": v.created_by,
        "created_at": v.created_at.isoformat(),
    }


def document_text(row: KnowledgeFile) -> str:
    """Treść dokumentu w indeksie: opis, dane obrazu albo uwaga i tekst pliku."""
    parts: list[str] = []
    if row.description.strip():
        parts.append(f"Opis: {row.description.strip()}")
    if GROUP_OF.get(row.kind) == "image":
        size = f", {row.width}×{row.height} px" if row.width and row.height else ""
        parts.append(f"Obraz {row.kind.upper()}{size}: {row.name}")
    elif not row.text.strip():
        parts.append(f"Plik {row.kind.upper()}: {row.name}")
    if row.warning and not row.text.strip():
        parts.append(row.warning)
    if row.text.strip():
        parts.append(row.text)
    return "\n\n".join(parts)


class FilesConnector:
    """Wgrane pliki źródła jako dokumenty indeksu. Zmiany zgłasza wgranie, więc bez sprawdzania w tle."""

    automatic = False

    def __init__(self, source: Source, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.source = source
        self.sessionmaker = sessionmaker
        self.notice = ""

    async def list(self, ref: str, include_children: bool) -> list[DocRef]:
        async with self.sessionmaker() as s:
            rows = await s.execute(
                select(KnowledgeFile.id, KnowledgeFile.updated_at).where(
                    KnowledgeFile.knowledge_id == self.source.id
                )
            )
            return [DocRef(file_id, updated.isoformat()) for file_id, updated in rows]

    async def fetch(self, ref: DocRef) -> Document:
        async with self.sessionmaker() as s:
            row = await s.get(KnowledgeFile, ref.external_id)
            if row is None or row.knowledge_id != self.source.id:
                raise SourceError("Plik został usunięty.", "gone")
            return Document(
                row.id,
                row.name,
                document_text(row),
                version=ref.version,
                updated_at=row.updated_at.isoformat(),
                attributes={
                    "file_id": row.id,
                    "file": row.name,
                    "kind": row.kind,
                    "content_type": row.content_type,
                    "version": row.version,
                },
            )


async def image_for_agent(
    s: AsyncSession, knowledge_id: str, file_id: str
) -> tuple[str, bytes] | None:
    """Bieżąca wersja obrazu do obejrzenia przez agenta (typ, bajty) albo ``None``."""
    row = await s.get(KnowledgeFile, file_id)
    if row is None or row.knowledge_id != knowledge_id or GROUP_OF.get(row.kind) != "image":
        return None
    if row.size > MAX_IMAGE_FOR_AGENT or row.kind == "bmp":
        return None
    version = await content(s, row)
    return version.content_type, version.data
