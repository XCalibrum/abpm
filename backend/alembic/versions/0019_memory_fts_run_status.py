# SPDX-License-Identifier: LicenseRef-ABPM
"""indeks FTS5 pamięci agentów i indeks statusu przebiegów

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-23 15:00:00
"""

from __future__ import annotations

from alembic import op

from modules.knowledge.store import FTS_BACKFILL, FTS_DDL

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs", schema=None) as batch_op:
        batch_op.create_index("ix_agent_runs_status", ["status"], unique=False)
    if op.get_bind().dialect.name == "sqlite":
        op.execute(FTS_DDL)
        op.execute(FTS_BACKFILL)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute("DROP TABLE IF EXISTS memory_fts")
    with op.batch_alter_table("agent_runs", schema=None) as batch_op:
        batch_op.drop_index("ix_agent_runs_status")
