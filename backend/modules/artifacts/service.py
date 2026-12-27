# SPDX-License-Identifier: LicenseRef-ABPM
"""Artefakty uruchomień (A17): pliki utworzone/zmienione przez agenta i linki z podsumowania.

Podsumowanie dla człowieka = ``AgentRun.result_text`` (prompt systemowy A10 każe agentowi kończyć
krótkim podsumowaniem). Hak ``collector`` wpinany w ``RunManager.post_run`` (``app/wiring.py``).
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import NotFound
from modules.artifacts.models import Artifact
from modules.runtime import AgentRun, PostRunHook, RunContext

MAX_FILES = 200
MAX_LINKS = 50
SKIP_DIRS = {"attachments", "node_modules", "__pycache__"}
URL = re.compile(r"https?://[^\s<>\"'`)\]]+")


def _changed_files(workdir: Path, since: datetime) -> list[tuple[str, int]]:
    """Pliki zmienione od startu uruchomienia (bez ukrytych, załączników i katalogów technicznych)."""
    if not workdir.is_dir():
        return []
    threshold = since.timestamp() - 1  # dokładność czasu systemu plików
    out: list[tuple[str, int]] = []
    for path in sorted(workdir.rglob("*")):
        rel = path.relative_to(workdir)
        if any(part.startswith(".") or part in SKIP_DIRS for part in rel.parts):
            continue
        if path.is_file() and path.stat().st_mtime >= threshold:
            out.append((rel.as_posix(), path.stat().st_size))
            if len(out) >= MAX_FILES:
                break
    return out


def extract_links(text: str) -> list[str]:
    seen: list[str] = []
    for match in URL.findall(text):
        url = match.rstrip(".,;:!?*")
        if url not in seen:
            seen.append(url)
    return seen[:MAX_LINKS]


def collector(sessionmaker: async_sessionmaker[AsyncSession]) -> PostRunHook:
    async def collect(ctx: RunContext) -> None:
        # kopie z ``fork_self`` piszą w katalogu rodzica: pliki zbiera tylko on, raz
        files = (
            [] if ctx.fork else await asyncio.to_thread(_changed_files, ctx.workdir, ctx.started_at)
        )
        links = extract_links(ctx.result_text)
        if not files and not links:
            return
        async with sessionmaker() as s:
            for rel, size in files:
                s.add(
                    Artifact(
                        run_id=ctx.run_id, kind="file", name=Path(rel).name, location=rel, size=size
                    )
                )
            for url in links:
                s.add(Artifact(run_id=ctx.run_id, kind="link", name=url[:300], location=url))
            await s.commit()

    return collect


def to_dict(a: Artifact) -> dict[str, Any]:
    return {
        "id": a.id,
        "run_id": a.run_id,
        "kind": a.kind,
        "name": a.name,
        "location": a.location,
        "size": a.size,
    }


async def for_run(s: AsyncSession, run_id: str) -> list[Artifact]:
    rows = await s.scalars(
        select(Artifact).where(Artifact.run_id == run_id).order_by(Artifact.kind, Artifact.location)
    )
    return list(rows)


async def for_runs(s: AsyncSession, run_ids: list[str]) -> dict[str, list[Artifact]]:
    """Artefakty wielu uruchomień jednym zapytaniem (przebieg procesu ma ich setki)."""
    out: dict[str, list[Artifact]] = {}
    if run_ids:
        rows = await s.scalars(
            select(Artifact)
            .where(Artifact.run_id.in_(run_ids))
            .order_by(Artifact.kind, Artifact.location)
        )
        for art in rows:
            out.setdefault(art.run_id, []).append(art)
    return out


async def file_path(s: AsyncSession, runs_dir: Path, artifact_id: str) -> tuple[Path, str]:
    """Ścieżka pliku artefaktu — tylko wewnątrz katalogu roboczego uruchomienia."""
    art = await s.get(Artifact, artifact_id)
    if art is None or art.kind != "file":
        raise NotFound("plik wyniku", artifact_id)
    run = await s.get(AgentRun, art.run_id)
    if run is None:
        raise NotFound("plik wyniku", artifact_id)
    root = (runs_dir / run.workdir).resolve()
    path = (root / art.location).resolve()
    if root not in path.parents or not path.is_file():
        raise NotFound("plik wyniku", artifact_id)
    return path, art.name
