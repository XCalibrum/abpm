# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt bezpieczeństwa, etap 11: dysk i pamięć. Stare katalogi przebiegów i domy usuniętych agentów są sprzątane,
za długi wiersz wyjścia CLI nie zostaje w pamięci, zdarzenie przebiegu w bazie ma limit rozmiaru."""

from __future__ import annotations

import io
import json
import os
import time
from datetime import timedelta
from pathlib import Path

from app import run_retention
from app.core.db import utcnow
from modules import identity
from modules.runtime import AgentRun
from modules.runtime.cli import bounded_lines
from modules.runtime.manager import EVENT_MAX, bounded_event


def test_overlong_cli_line_is_skipped_without_keeping_it():
    stream = io.StringIO("krótki\n" + "x" * 50 + "\nnastępny\n")
    assert list(bounded_lines(stream, limit=20)) == ["krótki\n", "następny\n"]


def test_run_event_is_capped_in_size():
    small = {"text": "ok"}
    assert bounded_event(small) is small
    big = bounded_event({"tool": "Read", "result": "a" * 200_000})
    assert big["tool"] == "Read" and "ucięto" in big["result"]
    assert len(json.dumps(big)) <= EVENT_MAX
    many = bounded_event({"items": ["b" * 7000] * 50})
    assert many == {"truncated": True, "size": many["size"]}


def _aged(path: Path, days: float) -> Path:
    path.mkdir(parents=True)
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))
    return path


async def test_old_run_dirs_and_orphan_agent_homes_are_pruned(client, container):
    agent = (await client.post("/api/agents", json={"name": "Sprzątany", "role": "Test"})).json()[
        "id"
    ]
    data = Path(container.settings.data_dir)
    old = _aged(data / "runs" / "stary", 40)
    used = _aged(data / "runs" / "uzywany", 40)
    fresh = _aged(data / "runs" / "swiezy", 1)
    internal = _aged(data / "runs" / "_complete", 40)
    orphan = _aged(data / "agents" / ("0" * 36), 3)
    home = _aged(data / "agents" / agent, 3)
    async with container.db.sessionmaker() as s:
        owner = (await identity.resolve_principal(s)).user_id
        s.add(
            AgentRun(
                agent_id=agent,
                agent_version=1,
                status="succeeded",
                prompt="x",
                workdir="uzywany",
                session_id="s",
                owner_id=owner,
                created_at=utcnow() - timedelta(days=2),
            )
        )
        await s.commit()
        assert await run_retention.prune_runs(s, data / "runs", 0) == []
        assert await run_retention.prune_runs(s, data / "runs", 30) == ["stary"]
        assert await run_retention.prune_agent_homes(s, data / "agents") == ["0" * 36]
    assert not old.exists() and not orphan.exists()
    assert used.exists() and fresh.exists() and internal.exists() and home.exists()
