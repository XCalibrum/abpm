# SPDX-License-Identifier: LicenseRef-ABPM
"""Przeniesienie aplikacji na inną bazę: zakładanie tabel, kopia danych i przełączenie bez restartu.

Kolejność: tabele w celu → praca w tle stoi, trwające przebiegi kończą się → blokada zapisu w starej bazie → kopia
w jednej transakcji i porównanie liczby wierszy → zapis wyboru (``app.core.db_target``) → przełączenie węzłów →
zdjęcie blokady. Do zapisu wyboru błąd albo przerwanie zostawia aplikację na starej bazie. Starej bazy nikt nie
zmienia, więc zawsze można do niej wrócić.

Stan leży w pliku ``<data_dir>/database-move.json``: widzą go wszystkie węzły (wspólny katalog danych, ADR-005),
a w trakcie przenoszenia baza nie jest dobrym miejscem na zapis. Plik nie zawiera haseł.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import func, select

from app import first_admin
from app.core import db_target, maintenance
from app.core.config import Settings
from app.core.db import create_engine, utcnow
from app.core.errors import DomainError
from app.database_check import (
    create_database,
    explain,
    head,
    inspect_target,
    schema_revision,
    upgrade,
)
from app.database_copy import CopyError, Report, copy_all, count_rows, lock_source, target_engine
from modules import audit
from modules.engine import ProcessRun
from modules.runtime import AgentRun

log = logging.getLogger("abpm.database")

FILE = "database-move.json"
CANCEL = "database-move.cancel"
#: po tylu sekundach ciszy uznajemy, że węzeł prowadzący przenoszenie zginął
STALE_SECONDS = 30.0
#: ile czekać na koniec trwających przebiegów
WAIT_RUNS_SECONDS = 600.0
#: blokada starej bazy trwa jeszcze chwilę po przełączeniu, aż zauważą je inne węzły
GRACE_SECONDS = 3.0
WATCH_SECONDS = 1.0

Mode = Literal["move", "switch"]
Stage = Literal["create", "schema", "wait", "copy", "switch"]
#: etapy, w których praca w tle stoi, i etapy bez zapisu
PAUSED = ("wait", "copy", "switch")
FROZEN = ("copy", "switch")


def _path(settings: Settings, name: str = FILE) -> Path:
    return Path(settings.data_dir) / name


def status(settings: Settings) -> dict[str, Any] | None:
    """Ostatnie albo trwające przenoszenie."""
    try:
        data: dict[str, Any] = json.loads(_path(settings).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data["state"] == "running" and time.time() - data["beat"] > STALE_SECONDS:
        data |= {"state": "failed", "error": "Przenoszenie przerwało zatrzymanie aplikacji."}
    return data


def running(settings: Settings) -> dict[str, Any] | None:
    found = status(settings)
    return found if found and found["state"] == "running" else None


class Job:
    """Jedno przenoszenie: stan w pliku, puls i przerwanie na życzenie z dowolnego węzła."""

    def __init__(self, settings: Settings, mode: Mode, source: str, target: str, actor: str):
        self.settings = settings
        self.data: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "state": "running",
            "stage": "schema",
            "mode": mode,
            "source": db_target.describe(source),
            "target": db_target.describe(target),
            "table": None,
            "rows": 0,
            "total": 0,
            "waiting_runs": 0,
            "orphans": {},
            "started_by": actor,
            "started_at": utcnow().isoformat(),
            "finished_at": None,
            "error": None,
        }
        self._written = 0.0
        _path(settings, CANCEL).unlink(missing_ok=True)
        self.write()

    def write(self, **changes: Any) -> None:
        self.data |= changes | {"beat": time.time()}
        path = _path(self.settings)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: ktoś właśnie czyta plik
                if attempt == 19:
                    raise
                time.sleep(0.01)
        self._written = time.monotonic()

    def stage(self, name: Stage, **changes: Any) -> None:
        log.info("Przenoszenie bazy: %s", name)
        self.write(stage=name, **changes)

    async def progress(self, table: str, _in_table: int, done: int) -> None:
        self.data |= {"table": table, "rows": done}
        if time.monotonic() - self._written > 0.4:
            self.write()

    async def beat(self, work: asyncio.Task[Any]) -> None:
        cancel = _path(self.settings, CANCEL)
        while True:
            await asyncio.sleep(1)
            if cancel.exists() and self.data["stage"] != "switch":
                work.cancel()
                return
            self.write()


async def _busy_runs(engine: Any) -> int:
    """Przebiegi, które jakiś węzeł właśnie prowadzi. Czekające na człowieka albo na czas nie przeszkadzają."""
    now = utcnow()
    total = 0
    async with engine.connect() as conn:
        for model in (AgentRun, ProcessRun):
            total += int(
                await conn.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(model.status == "running", model.lease_until > now)
                )
                or 0
            )
    return total


async def start(
    app_state: Any, *, mode: Mode, target: str, confirm: str, actor: str
) -> dict[str, Any]:
    c = app_state.container
    settings: Settings = c.settings
    if running(settings) or getattr(app_state, "database_move", None) is not None:
        raise DomainError("database.busy", "Przenoszenie bazy już trwa.", status_code=409)
    source = c.db.url
    found = await inspect_target(target, source)
    _allowed(found, mode, confirm)
    job = Job(settings, mode, source, target, actor)
    app_state.database_move = asyncio.create_task(_guarded(app_state, job, found, source, target))
    return job.data


def _allowed(found: dict[str, Any], mode: Mode, confirm: str) -> None:
    def refuse(code: str, message: str) -> DomainError:
        return DomainError(f"database.{code}", message, status_code=409)

    state = found["state"]
    if found["problems"]:
        raise refuse("problems", "Ta baza nie spełnia wymagań. Sprawdź połączenie i popraw je.")
    if state == "foreign":
        raise refuse("foreign", "W tej bazie są tabele innej aplikacji. Wskaż pustą bazę.")
    if state == "newer":
        raise refuse(
            "newer", "Ta baza pochodzi z nowszej wersji XBPM. Najpierw zaktualizuj aplikację."
        )
    if mode == "move":
        if state == "current":
            raise refuse("current", "To jest baza, z której aplikacja już korzysta.")
        if found["data_problems"]:
            raise refuse("data", "Część danych nie zmieści się w tabelach PostgreSQL.")
        name = Path(found["target"]["database"]).name
        if state == "xbpm" and confirm.strip() != name:
            raise refuse(
                "confirm", f"Dane w bazie docelowej zostaną zastąpione. Wpisz jej nazwę: {name}."
            )


def cancel(settings: Settings) -> None:
    found = running(settings)
    if found is None or found["stage"] == "switch":
        raise DomainError("database.idle", "Nie ma czego przerwać.", status_code=409)
    _path(settings, CANCEL).touch()


async def _guarded(
    app_state: Any, job: Job, found: dict[str, Any], source: str, target: str
) -> None:
    c = app_state.container
    work = asyncio.create_task(_work(app_state, job, found, source, target))
    beat = asyncio.create_task(job.beat(work))
    try:
        await work
        job.write(state="done", table=None, finished_at=utcnow().isoformat())
    except asyncio.CancelledError:
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await work
        job.write(
            state="cancelled", error="Przerwano przenoszenie.", finished_at=utcnow().isoformat()
        )
    except Exception as exc:
        log.exception("Przenoszenie bazy nie powiodło się")
        known = isinstance(exc, CopyError | DomainError)
        job.write(
            state="failed",
            error=str(exc) if known else explain(exc),
            finished_at=utcnow().isoformat(),
        )
    finally:
        beat.cancel()
        _path(job.settings, CANCEL).unlink(missing_ok=True)
        apply_pause(app_state)
        app_state.database_move = None
        await _audit(c, job)


async def _audit(c: Any, job: Job) -> None:
    """Ślad w bazie, z której aplikacja teraz korzysta."""
    keys = ("mode", "state", "source", "target", "rows", "orphans", "error")
    with contextlib.suppress(Exception):
        async with c.db.sessionmaker() as s:
            audit.record(
                s,
                action="database.move" if job.data["mode"] == "move" else "database.switch",
                actor_type=audit.ActorType.USER,
                actor_id=job.data["started_by"],
                outcome="success" if job.data["state"] == "done" else "failure",
                target_type="app",
                data={k: job.data[k] for k in keys},
            )
            await s.commit()


async def _work(
    app_state: Any, job: Job, found: dict[str, Any], source_url: str, target_url: str
) -> None:
    c = app_state.container
    if found["state"] == "missing" and found["target"]["kind"] == "postgresql":
        job.stage("create")
        await create_database(target_url)
    job.stage("schema")
    await asyncio.to_thread(upgrade, target_url)

    source = create_engine(source_url, pool_size=1, max_overflow=1)
    target = target_engine(target_url)
    try:
        job.stage("wait")
        apply_pause(app_state)
        deadline = time.monotonic() + WAIT_RUNS_SECONDS
        quiet = 0
        while quiet < 2:  # dwa puste odczyty pod rząd: inne węzły zdążyły zatrzymać zegary
            busy = await _busy_runs(source)
            quiet = 0 if busy else quiet + 1
            if busy != job.data["waiting_runs"]:
                job.write(waiting_runs=busy)
            if time.monotonic() > deadline:
                raise CopyError(
                    f"Nie doczekaliśmy się końca trwających przebiegów ({busy}). Spróbuj, gdy będzie spokojniej."
                )
            await asyncio.sleep(WATCH_SECONDS)

        job.stage("copy", waiting_runs=0)
        apply_pause(app_state)
        async with source.connect() as old:
            await lock_source(old)
            try:
                if await old.run_sync(schema_revision) != head():
                    raise CopyError("Tabele bieżącej bazy są w innej wersji niż aplikacja.")
                if job.data["mode"] == "move":
                    job.write(total=sum((await count_rows(old)).values()))
                    report = Report()
                    async with target.begin() as new:
                        report = await copy_all(old, new, job.progress)
                        # ostatnia chwila na przerwanie: od tego miejsca zmiana ma dojść do końca
                        job.stage("switch", rows=report.total, orphans=report.orphans)
                else:
                    job.stage("switch")
                # ta sama baza z innym loginem nie jest „poprzednią” bazą
                stored = db_target.load(c.settings) if found["state"] == "current" else None
                previous = stored.previous if stored else source_url
                if found["state"] == "current" and stored is None:
                    previous = None
                await asyncio.shield(_switch(app_state, previous, target_url))
            finally:
                await old.rollback()
    finally:
        await source.dispose()
        await target.dispose()
    if c.settings.auth_enabled:
        await first_admin.ensure(c.db.sessionmaker, c.settings)


async def _switch(app_state: Any, previous: str | None, target_url: str) -> None:
    c = app_state.container
    db_target.save(c.settings, target_url, previous)
    await c.db.swap(target_url)
    await asyncio.sleep(GRACE_SECONDS)


def paused(app_state: Any) -> bool:
    return bool(getattr(app_state, "database_paused", False))


def apply_pause(app_state: Any) -> None:
    """Stan z pliku na ten węzeł: brak zapisu z żądań i zatrzymana praca w tle."""
    from app.api.internal import start_background, stop_background

    settings: Settings = app_state.container.settings
    found = running(settings)
    stage = found["stage"] if found else None
    maintenance.freeze(stage in FROZEN)
    pause = stage in PAUSED
    if pause and not paused(app_state):
        app_state.database_paused = True
        app_state.database_resume = getattr(app_state, "ticker", None) is not None
        stop_background(app_state)
    elif not pause and paused(app_state):
        app_state.database_paused = False
        # w klastrze wraca do pracy węzeł wybrany przez ``leader_loop``
        if app_state.database_resume and settings.node_role != "auto":
            app_state.database_restart = asyncio.create_task(start_background(app_state))


async def watch_loop(app_state: Any) -> None:
    """Każdy węzeł co sekundę sprawdza plik przenoszenia i wybraną bazę. Przełącza się sam."""
    c = app_state.container
    settings: Settings = c.settings
    seen: float | None = None
    while True:
        try:
            # najpierw baza, potem koniec przerwy: praca w tle nie może ruszyć na starej
            path = db_target.path_of(settings)
            stamp = path.stat().st_mtime if path.exists() else None
            if stamp != seen:
                wanted = db_target.effective_url(settings)
                if wanted != c.db.url:
                    log.info("Węzeł przechodzi na wybraną bazę danych")
                    await c.db.swap(wanted)
                seen = stamp
            apply_pause(app_state)
        except Exception:
            log.warning("Nie udało się sprawdzić wybranej bazy danych", exc_info=True)
        await asyncio.sleep(WATCH_SECONDS)
