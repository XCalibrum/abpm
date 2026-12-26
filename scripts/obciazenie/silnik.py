# SPDX-License-Identifier: LicenseRef-ABPM
"""Cykl silnika, sprzątanie i wyzwalacze przy tysiącach czekających przebiegów (bez API, bez AI).

Uruchamiać z katalogu ``backend`` na KOPII bazy z ``zasiej.py`` (skrypt ją zmienia):

    python ../scripts/obciazenie/silnik.py C:/sciezka/kopia.db [--budzone 3000]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from collections.abc import Awaitable
from datetime import timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import func, select, update

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.db import utcnow
from app.wiring import build_container
from modules.engine import ProcessRun, StepRun


class Errors(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if record.exc_info and record.exc_info[1] is not None:
            text += f" | {type(record.exc_info[1]).__name__}: {str(record.exc_info[1])[:150]}"
        self.messages.append(text)


async def timed(name: str, work: Awaitable[Any]) -> Any:
    started = time.perf_counter()
    result = await work
    print(f"{name:<40} {(time.perf_counter() - started) * 1000:>9.0f} ms  wynik={result}")
    return result


async def main(path: Path, woken: int) -> None:
    if path.name == "abpm.db" or not path.exists():  # noqa: ASYNC240 (skrypt)
        raise SystemExit("Podaj kopię bazy z zasiej.py (nie abpm.db).")
    errors = Errors()
    logging.getLogger().addHandler(errors)
    settings = Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{path.resolve().as_posix()}",  # noqa: ASYNC240
        data_dir=str(path.resolve().parent / "data"),  # noqa: ASYNC240
    )
    c = build_container(settings)
    async with c.db.sessionmaker() as s:
        ids = list(
            await s.scalars(
                select(ProcessRun.id).where(ProcessRun.status == "waiting_time").limit(woken)
            )
        )
        records = {
            run_id: rec_id
            for run_id, rec_id in await s.execute(
                select(StepRun.run_id, StepRun.id).where(StepRun.run_id.in_(ids), StepRun.seq == 0)
            )
        }
        past = utcnow() - timedelta(seconds=1)
        for run_id in ids:
            pending = {"phase": "wait", "record": records[run_id]}
            await s.execute(
                update(ProcessRun)
                .where(ProcessRun.id == run_id)
                .values(wake_at=past, state={"results": [], "rounds": {}, "pending": pending})
            )
        await s.commit()
    print(f"przebiegi do obudzenia: {len(ids)}")

    engine = c.engine
    await timed("tick (nic więcej w kolejce)", engine.tick())
    started = time.perf_counter()
    while engine.active_count():
        await asyncio.sleep(0.5)
    print(f"{'dokończenie obudzonych':<40} {(time.perf_counter() - started) * 1000:>9.0f} ms")
    async with c.db.sessionmaker() as s:
        rows = await s.execute(
            select(ProcessRun.status, func.count())
            .where(ProcessRun.id.in_(ids))
            .group_by(ProcessRun.status)
        )
        print("stany obudzonych:", dict(rows.all()))
    for attempt in range(1, 4):
        print(f"--- cykl {attempt}")
        await timed("tick", engine.tick())
        await timed("sweep_locks", engine._sweep_locks())
        await timed("wake_lock_waiters", engine._wake_lock_waiters())
        await timed("wake_forks", engine._wake_forks())
        await timed("settle_worlds", engine.settle_worlds())
        await timed("recover", engine.recover(startup=False))
        await timed("runs.recover", c.runs.recover())
        await timed("triggers.retry_pending", c.triggers.retry_pending())
        await timed("triggers.schedule_tick", c.triggers.schedule_tick())
    print(f"błędy w logu: {len(errors.messages)}")
    for text in errors.messages[:5]:
        print("  ", text[:300])
    await engine.shutdown()
    await c.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--budzone", type=int, default=3000)
    args = ap.parse_args()
    asyncio.run(main(Path(args.db), args.budzone))
