# SPDX-License-Identifier: LicenseRef-ABPM
"""Migracja 0053: zdarzenia „done” bez przebiegu dostają status „bez odbiorcy”."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]


def test_0053_marks_done_events_without_runs_as_unmatched(tmp_path: Path):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'events.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "0052")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, is_active, is_technical, created_at)"
                " VALUES ('u1', 'jan', 'Jan', 1, 0, '2026-01-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO trigger_services (id, name, kind, event_name, enabled, config, created_at,"
                " owner_id, updated_at) VALUES ('s1', 'Kafka', 'kafka', 'NewOrder', 1, '{}',"
                " '2026-01-01', 'u1', '2026-01-01')"
            )
        )
        for eid, status, runs in (
            ("e1", "done", "{}"),
            ("e2", "done", '{"p1": "r1"}'),
            ("e3", "failed", "{}"),
        ):
            conn.execute(
                text(
                    "INSERT INTO trigger_events (id, service_id, event_name, payload, status, attempts,"
                    " runs, received_at) VALUES (:id, 's1', 'NewOrder', '{}', :status, 1, :runs,"
                    " '2026-12-01')"
                ),
                {"id": eid, "status": status, "runs": runs},
            )
    command.upgrade(cfg, "0053")
    with engine.connect() as conn:
        rows = dict(conn.execute(text("SELECT id, status FROM trigger_events")).all())
        reason = conn.execute(text("SELECT error FROM trigger_events WHERE id = 'e1'")).scalar()
    assert rows == {"e1": "unmatched", "e2": "done", "e3": "failed"}
    assert "Żaden opublikowany proces" in reason
    command.downgrade(cfg, "0052")
    with engine.connect() as conn:
        assert (
            conn.execute(text("SELECT status FROM trigger_events WHERE id = 'e1'")).scalar()
            == "done"
        )
    engine.dispose()
