# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka plików agentów: własna kopia pliku w ``<data_dir>/library/<id>``, widoczność jak w innych zasobach.

Kopię robi hak ``collector`` po przebiegu agenta (pliki z artefaktów A17) albo narzędzie agenta „Biblioteka”.
Plik nie zależy od katalogu roboczego ani od przebiegu, więc zostaje po wyczyszczeniu rozmowy.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import mimetypes
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from sqlalchemy import ColumnElement, Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import listing
from app.core.db import utcnow
from app.core.errors import NotFound
from app.core.text import contains
from modules import agents, artifacts, settings
from modules.identity import Folder, Principal, access, new_id
from modules.library.models import LibraryFile
from modules.runtime import AgentRun, PostRunHook, RunContext

log = logging.getLogger(__name__)

KIND = "plik biblioteki"
SOURCES = ("chat", "process", "agent", "tool")
TEXT_PREVIEW_BYTES = 200_000
BACKFILL_MARK = ".backfilled"
CHUNK = 1 << 20
#: typy, które przeglądarka pokazuje jako obraz w ``<img>`` (SVG w obrazku nie uruchamia skryptów)
IMAGE_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
TEXT_SUFFIXES = {
    ".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".log", ".html", ".htm",
    ".py", ".js", ".ts", ".sql", ".ini", ".toml", ".css", ".svg",
}  # fmt: skip


def store_dir(data_dir: Path) -> Path:
    return data_dir / "library"


def stored_path(data_dir: Path, file_id: str) -> Path:
    """Ścieżka kopii pliku; identyfikator jest wygenerowany przez serwer, ale i tak sprawdzamy, że nie wychodzi z katalogu."""
    root = store_dir(data_dir).resolve()
    path = (root / file_id).resolve()
    if path.parent != root:
        raise NotFound(KIND, file_id)
    return path


def source_of(run_kind: str) -> str:
    return {"chat": "chat", "process": "process"}.get(run_kind, "agent")


def media_type_of(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def _copy_hashed(src: Path, dest: Path, max_bytes: int) -> tuple[int, str] | None:
    """Kopiuje plik i liczy sumę. ``None`` — plik za duży (kopia nie zostaje)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with src.open("rb") as r, dest.open("wb") as w:
            while chunk := r.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise OverflowError
                digest.update(chunk)
                w.write(chunk)
    except OverflowError:
        dest.unlink(missing_ok=True)
        return None
    except OSError:
        dest.unlink(missing_ok=True)
        raise
    return size, digest.hexdigest()


async def max_bytes(s: AsyncSession) -> int:
    return int(await settings.get_value(s, settings.LIBRARY_MAX_FILE_MB)) * 1024 * 1024


async def add_file(
    s: AsyncSession,
    data_dir: Path,
    src: Path,
    *,
    owner_id: str,
    name: str,
    source: str,
    run_id: str | None = None,
    source_ref: str | None = None,
    agent_id: str | None = None,
    agent_name: str = "",
    origin_path: str = "",
    folder_id: str | None = None,
    dedupe: bool = True,
) -> LibraryFile | None:
    """Dodaje kopię pliku. ``None`` — plik za duży albo ten sam plik już tu jest (ta sama rozmowa/proces)."""
    limit = await max_bytes(s)
    row = LibraryFile(
        owner_id=owner_id,
        name=name[:300] or "plik",
        media_type=media_type_of(name),
        source=source,
        run_id=run_id,
        source_ref=source_ref,
        agent_id=agent_id,
        agent_name=agent_name[:120],
        origin_path=origin_path[:2000],
        folder_id=folder_id,
    )
    row.id = new_id()
    dest = stored_path(data_dir, row.id)
    result = await asyncio.to_thread(_copy_hashed, src, dest, limit)
    if result is None:
        return None
    row.size, row.sha256 = result
    if dedupe and source_ref and origin_path:
        same = await s.scalar(
            select(LibraryFile.id).where(
                LibraryFile.owner_id == owner_id,
                LibraryFile.source_ref == source_ref,
                LibraryFile.origin_path == origin_path,
                LibraryFile.sha256 == row.sha256,
            )
        )
        if same:
            dest.unlink(missing_ok=True)
            return None
    s.add(row)
    await s.flush()
    return row


async def _run_info(s: AsyncSession, run_id: str) -> tuple[AgentRun, str] | None:
    run = await s.get(AgentRun, run_id)
    if run is None:
        return None
    agent = await s.get(agents.Agent, run.agent_id)
    return run, agent.name if agent else ""


async def ingest_run(s: AsyncSession, data_dir: Path, runs_dir: Path, run_id: str) -> int:
    """Kopiuje do biblioteki pliki z artefaktów przebiegu. Zwraca liczbę nowych plików."""
    info = await _run_info(s, run_id)
    if info is None:
        return 0
    run, agent_name = info
    added = 0
    for art in await artifacts.for_run(s, run_id):
        if art.kind != "file":
            continue
        try:
            path, name = await artifacts.file_path(s, runs_dir, art.id)
        except NotFound:
            continue
        ref = run.conversation_id if run.kind == "chat" else (run.context_ref or run.id)
        row = await add_file(
            s,
            data_dir,
            path,
            owner_id=run.owner_id,
            name=name,
            source=source_of(run.kind),
            run_id=run.id,
            source_ref=ref or run.id,
            agent_id=run.agent_id,
            agent_name=agent_name,
            origin_path=art.location,
        )
        added += row is not None
    return added


def collector(
    sessionmaker: async_sessionmaker[AsyncSession], data_dir: Path, runs_dir: Path
) -> PostRunHook:
    """Hak ``RunManager.post_run``: po hasku artefaktów (A17), bo korzysta z jego wpisów."""

    async def collect(ctx: RunContext) -> None:
        async with sessionmaker() as s:
            if await ingest_run(s, data_dir, runs_dir, ctx.run_id):
                await s.commit()

    return collect


async def backfill(
    sessionmaker: async_sessionmaker[AsyncSession], data_dir: Path, runs_dir: Path
) -> int:
    """Jednorazowe dociągnięcie artefaktów sprzed biblioteki. Znacznik w katalogu danych chroni przed ponownym
    dodaniem plików, które użytkownik usunął z biblioteki."""
    mark = store_dir(data_dir) / BACKFILL_MARK
    if mark.exists():
        return 0
    total = 0
    async with sessionmaker() as s:
        run_ids = list(
            await s.scalars(
                select(artifacts.Artifact.run_id)
                .where(artifacts.Artifact.kind == "file")
                .group_by(artifacts.Artifact.run_id)
            )
        )
    for run_id in run_ids:
        try:
            async with sessionmaker() as s:
                added = await ingest_run(s, data_dir, runs_dir, run_id)
                await s.commit()
            total += added
        except Exception:
            log.exception("Dociąganie plików przebiegu %s do biblioteki zawiodło", run_id)
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(utcnow().isoformat(), encoding="utf-8")
    return total


# --- widoczność i listy ---------------------------------------------------------------------------


def _public(p: Principal) -> ColumnElement[bool]:
    """Publiczny i nie w cudzym prywatnym folderze."""
    public = LibraryFile.visibility == "public"
    if p.hidden_ids:
        return and_(public, LibraryFile.id.not_in(p.hidden_ids))
    return public


def _visible(stmt: Select[Any], p: Principal, scope: str) -> Select[Any]:
    """Biblioteka jest osobista: ``mine`` (domyślnie) to własne pliki, ``shared`` cudze, które ktoś udostępnił
    (także administratorowi, który nie ogląda cudzej biblioteki hurtem)."""
    if scope == "shared":
        theirs = or_(_public(p), LibraryFile.id.in_(list(p.shared_ids)))
        return stmt.where(LibraryFile.owner_id != p.user_id, theirs)
    if scope == "all":
        return stmt.where(
            or_(
                LibraryFile.owner_id == p.user_id,
                _public(p),
                LibraryFile.id.in_(list(p.shared_ids)),
            )
        )
    return stmt.where(LibraryFile.owner_id == p.user_id)


async def search(
    s: AsyncSession,
    p: Principal,
    *,
    q: str = "",
    scope: str = "mine",
    source: str | None = None,
    folder_id: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: str = "new",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[LibraryFile], int]:
    stmt = _visible(select(LibraryFile), p, scope)
    if wanted := [x for x in listing.picked(source) if x in SOURCES]:
        stmt = stmt.where(LibraryFile.source.in_(wanted))
    if folder_id == "root":
        stmt = stmt.where(LibraryFile.folder_id.is_(None))
    elif folder_id:
        stmt = stmt.where(LibraryFile.folder_id == folder_id)
    if q.strip():
        stmt = stmt.where(or_(contains(LibraryFile.name, q), contains(LibraryFile.agent_name, q)))
    if date_from:
        stmt = stmt.where(LibraryFile.created_at >= date_from)
    if date_to:
        stmt = stmt.where(LibraryFile.created_at < date_to)
    total = int(await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    order = {
        "old": LibraryFile.created_at.asc(),
        "name": func.lower(LibraryFile.name).asc(),
        "name_desc": func.lower(LibraryFile.name).desc(),
        "size": LibraryFile.size.desc(),
    }.get(sort, LibraryFile.created_at.desc())
    rows = await s.scalars(stmt.order_by(order, LibraryFile.id).limit(limit).offset(offset))
    return list(rows), total


async def visible_by_ids(s: AsyncSession, p: Principal, ids: list[str]) -> list[LibraryFile]:
    """Pliki z podanych, które ta osoba widzi."""
    stmt = _visible(select(LibraryFile).where(LibraryFile.id.in_(ids)), p, "all")
    return list(await s.scalars(stmt))


async def folder_counts(s: AsyncSession, p: Principal, scope: str = "mine") -> dict[str, int]:
    """Liczba widocznych plików w każdym folderze (kafelek folderu na liście)."""
    # dwie kolumny: ``_visible`` tylko zawęża wiersze, a odczyt po nazwach nie zależy od typów SQLAlchemy
    counted = cast("Select[Any]", select(LibraryFile.folder_id, func.count().label("n")))
    stmt = _visible(counted, p, scope)
    rows = await s.execute(
        stmt.where(LibraryFile.folder_id.is_not(None)).group_by(LibraryFile.folder_id)
    )
    return {str(row["folder_id"]): int(row["n"]) for row in rows.mappings()}


async def get(s: AsyncSession, p: Principal, file_id: str) -> LibraryFile:
    """Plik widzi właściciel i ten, komu go udostępniono. Administrator cudzego prywatnego pliku nie widzi (biblioteka
    jest osobista), cudzy wygląda jak nieistniejący (404)."""
    row = await s.get(LibraryFile, file_id)
    if row is None or not (
        row.owner_id == p.user_id
        or (row.visibility == "public" and row.id not in p.hidden_ids)
        or row.id in p.shared_ids
    ):
        raise NotFound(KIND, file_id)
    return row


async def get_own(s: AsyncSession, p: Principal, file_id: str) -> LibraryFile:
    """Zmiany (przeniesienie, widoczność, usunięcie): właściciel, a przy pliku widocznym dla wszystkich także administrator."""
    row = await get(s, p, file_id)
    access.ensure_edit(p, row, KIND)
    return row


async def delete_file(s: AsyncSession, p: Principal, data_dir: Path, file_id: str) -> None:
    row = await get_own(s, p, file_id)
    await _remove(s, data_dir, [row])


async def _remove(s: AsyncSession, data_dir: Path, rows: list[LibraryFile]) -> None:
    for row in rows:
        stored_path(data_dir, row.id).unlink(missing_ok=True)
        await s.delete(row)
    await s.flush()


async def purge_old(
    sessionmaker: async_sessionmaker[AsyncSession], data_dir: Path, now: datetime | None = None
) -> int:
    """Usuwa pliki starsze niż czas przechowywania z Ustawień (0 = bez limitu)."""
    async with sessionmaker() as s:
        days = int(await settings.get_value(s, settings.LIBRARY_RETENTION_DAYS))
        if days <= 0:
            return 0
        cutoff = (now or utcnow()) - timedelta(days=days)
        rows = list(await s.scalars(select(LibraryFile).where(LibraryFile.created_at < cutoff)))
        await _remove(s, data_dir, rows)
        await s.commit()
        return len(rows)


async def sweep_loop(
    sessionmaker: async_sessionmaker[AsyncSession], data_dir: Path, runs_dir: Path
) -> None:
    """Na starcie dociąga stare artefakty (raz), potem co godzinę czyści pliki po czasie przechowywania."""
    try:
        await backfill(sessionmaker, data_dir, runs_dir)
    except Exception:
        log.exception("Dociąganie starych plików do biblioteki zawiodło")
    while True:
        try:
            await purge_old(sessionmaker, data_dir)
        except Exception:
            log.exception("Czyszczenie starych plików biblioteki zawiodło")
        await asyncio.sleep(3600)


async def delete_owner_files(s: AsyncSession, data_dir: Path, owner_id: str) -> None:
    rows = list(await s.scalars(select(LibraryFile).where(LibraryFile.owner_id == owner_id)))
    await _remove(s, data_dir, rows)
    await s.execute(delete(LibraryFile).where(LibraryFile.owner_id == owner_id))


def is_image(name: str) -> bool:
    return Path(name).suffix.lower() in IMAGE_TYPES


def is_text(name: str) -> bool:
    return Path(name).suffix.lower() in TEXT_SUFFIXES


def read_text(path: Path) -> tuple[str, bool]:
    """Początek pliku jako tekst (UTF-8 z zamianą błędnych bajtów) i znacznik, że plik ucięto."""
    with path.open("rb") as f:
        data = f.read(TEXT_PREVIEW_BYTES + 1)
    return data[:TEXT_PREVIEW_BYTES].decode("utf-8", errors="replace"), len(
        data
    ) > TEXT_PREVIEW_BYTES


def to_dict(row: LibraryFile, p: Principal) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "media_type": row.media_type,
        "size": row.size,
        "source": row.source,
        "run_id": row.run_id,
        "source_ref": row.source_ref,
        "agent_id": row.agent_id,
        "agent_name": row.agent_name,
        "folder_id": row.folder_id,
        "visibility": row.visibility,
        "owner_id": row.owner_id,
        "mine": row.owner_id == p.user_id,
        "image": is_image(row.name),
        "text": is_text(row.name),
        "created_at": row.created_at.isoformat(),
    }


async def folder_path(s: AsyncSession, folder_id: str | None) -> str:
    """Ścieżka folderu „A/B/C” (pusta dla katalogu głównego)."""
    parts: list[str] = []
    while folder_id and len(parts) < 10:
        folder = await s.get(Folder, folder_id)
        if folder is None:
            break
        parts.append(folder.name)
        folder_id = folder.parent_id
    return "/".join(reversed(parts))


def clean_name(name: str) -> str:
    """Nazwa pliku bez ścieżki i znaków sterujących."""
    base = Path(name.replace("\\", "/")).name.strip()
    base = "".join(c for c in base if c >= " " and c not in '<>:"|?*')
    return base[:300]
