# SPDX-License-Identifier: LicenseRef-ABPM
"""Zużycie AI per wywołanie (tabela ai_usage) z uzupełnieniem z dotychczasowych przebiegów i wywołań.

Revision ID: 0099
Revises: 0098
"""

from __future__ import annotations

import json
import uuid
from typing import Any

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0099"
down_revision = "0098"
branch_labels = None
depends_on = None

RUN_SOURCE = {"chat": "chat", "process": "process", "repair": "repair", "agent": "agent"}
CALL_SOURCE = {"text_assist": "assist", "designer": "assist", "repair": "repair"}


def _int(value: Any) -> int:
    return int(value) if isinstance(value, int | float) and not isinstance(value, bool) else 0


def _usage(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _ms(start: Any, end: Any) -> int | None:
    if start is None or end is None or isinstance(start, str) or isinstance(end, str):
        return None  # SQLite zwraca tekst: czas policzy zapytanie na końcu uzupełniania
    return int((end - start).total_seconds() * 1000)


def _backfill() -> None:
    bind = op.get_bind()
    pages = {
        str(r[0])
        for r in bind.execute(sa.text("SELECT id FROM conversations WHERE page_id IS NOT NULL"))
    }
    processes = {
        str(r[0]): r[1] for r in bind.execute(sa.text("SELECT id, process_id FROM process_runs"))
    }
    runs = list(
        bind.execute(
            sa.text(
                "SELECT id, kind, status, runtime, model, owner_id, agent_id, conversation_id, "
                "context_ref, parent_run_id, usage, cost_usd, num_turns, created_at, started_at, "
                "finished_at FROM agent_runs ORDER BY created_at"
            )
        )
    )
    meta: dict[str, tuple[str, str | None]] = {}
    rows: list[dict[str, Any]] = []
    for r in runs:
        kind = str(r.kind or "agent")
        process_run = r.context_ref if kind == "process" else None
        if kind == "delegation" and r.parent_run_id in meta:
            source, process_run = meta[r.parent_run_id]
        elif kind == "chat" and r.conversation_id in pages:
            source = "page"
        else:
            source = RUN_SOURCE.get(kind, "agent")
        meta[r.id] = (source, process_run)
        usage = _usage(r.usage)
        counts = {
            "input_tokens": _int(usage.get("input_tokens")),
            "output_tokens": _int(usage.get("output_tokens")),
            "cache_read_tokens": _int(usage.get("cache_read_input_tokens")),
            "cache_write_tokens": _int(usage.get("cache_creation_input_tokens")),
        }
        rows.append(
            {
                "id": str(uuid.uuid4()),
                "source": source,
                "kind": kind,
                "status": r.status,
                "runtime": r.runtime,
                "model": r.model,
                "owner_id": r.owner_id,
                "agent_id": r.agent_id,
                "run_id": r.id,
                "conversation_id": r.conversation_id if source in ("chat", "page") else None,
                "process_id": processes.get(process_run or ""),
                "process_run_id": process_run,
                **counts,
                "tokens": sum(counts.values()),
                "cost_usd": r.cost_usd,
                "num_turns": r.num_turns,
                "created_at": r.created_at,
                "started_at": r.started_at,
                "finished_at": r.finished_at,
            }
        )
    calls = list(
        bind.execute(
            sa.text(
                "SELECT kind, status, runtime, model, owner_id, context_ref, duration_ms, created_at "
                "FROM ai_calls"
            )
        )
    )
    for c in calls:
        process_run = c.context_ref if c.context_ref in processes else None
        rows.append(
            {
                "id": str(uuid.uuid4()),
                "source": CALL_SOURCE.get(str(c.kind), "process" if process_run else "assist"),
                "kind": c.kind,
                "status": c.status,
                "runtime": c.runtime,
                "model": c.model,
                "owner_id": c.owner_id,
                "agent_id": None,
                "run_id": None,
                "conversation_id": None,
                "process_id": processes.get(process_run or ""),
                "process_run_id": process_run,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "cache_write_tokens": 0,
                "tokens": 0,
                "cost_usd": None,
                "num_turns": None,
                "created_at": c.created_at,
                "started_at": None,
                "finished_at": c.created_at,
                "duration_ms": c.duration_ms,
            }
        )
    if not rows:
        return
    insert = sa.text(
        "INSERT INTO ai_usage (id, source, kind, status, runtime, model, owner_id, agent_id, run_id, "
        "conversation_id, process_id, process_run_id, input_tokens, output_tokens, cache_read_tokens, "
        "cache_write_tokens, tokens, cost_usd, num_turns, duration_ms, created_at, finished_at) VALUES "
        "(:id, :source, :kind, :status, :runtime, :model, :owner_id, :agent_id, :run_id, "
        ":conversation_id, :process_id, :process_run_id, :input_tokens, :output_tokens, "
        ":cache_read_tokens, :cache_write_tokens, :tokens, :cost_usd, :num_turns, :duration_ms, "
        ":created_at, :finished_at)"
    )
    for row in rows:
        row.setdefault("duration_ms", _ms(row["started_at"], row["finished_at"]))
        row.pop("started_at")
    bind.execute(insert, rows)
    # SQLite oddaje czasy jako tekst: czas wykonania przebiegów liczy sama baza
    if bind.dialect.name == "sqlite":
        bind.execute(
            sa.text(
                "UPDATE ai_usage SET duration_ms = CAST(ROUND((julianday((SELECT finished_at FROM "
                "agent_runs a WHERE a.id = ai_usage.run_id)) - julianday((SELECT started_at FROM "
                "agent_runs a WHERE a.id = ai_usage.run_id))) * 86400000) AS INTEGER) "
                "WHERE run_id IS NOT NULL AND duration_ms IS NULL"
            )
        )


def upgrade() -> None:
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("runtime", sa.String(32), nullable=True),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("owner_id", sa.String(36), nullable=True),
        sa.Column("agent_id", sa.String(36), nullable=True),
        sa.Column("run_id", sa.String(36), nullable=True),
        sa.Column("conversation_id", sa.String(36), nullable=True),
        sa.Column("process_id", sa.String(36), nullable=True),
        sa.Column("process_run_id", sa.String(36), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=False),
        sa.Column("tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("num_turns", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("finished_at", UTCDateTime(), nullable=True),
    )
    op.create_index("ix_ai_usage_created", "ai_usage", ["created_at"])
    op.create_index("ix_ai_usage_agent", "ai_usage", ["agent_id", "created_at"])
    op.create_index("ix_ai_usage_owner", "ai_usage", ["owner_id", "created_at"])
    op.create_index("ix_ai_usage_process", "ai_usage", ["process_id", "created_at"])
    op.create_index("ix_ai_usage_run", "ai_usage", ["run_id"])
    _backfill()


def downgrade() -> None:
    for name in (
        "ix_ai_usage_run",
        "ix_ai_usage_process",
        "ix_ai_usage_owner",
        "ix_ai_usage_agent",
        "ix_ai_usage_created",
    ):
        op.drop_index(name, table_name="ai_usage")
    op.drop_table("ai_usage")
