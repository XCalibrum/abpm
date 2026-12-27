# SPDX-License-Identifier: LicenseRef-ABPM
"""Bariera na obcych danych: wstrzymane wywołania, decyzja w obserwacji i oznaczenie przebiegu agenta.

Revision ID: 0124
Revises: 0123
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0124"
down_revision = "0123"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "taint_holds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("scope", sa.String(48), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column(
            "agent_run_id",
            sa.String(36),
            sa.ForeignKey("agent_runs.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "process_run_id",
            sa.String(36),
            sa.ForeignKey("process_runs.id", ondelete="CASCADE"),
        ),
        sa.Column("step_id", sa.String(40)),
        sa.Column("task_id", sa.String(36)),
        sa.Column("service_id", sa.String(36)),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("tool", sa.String(160), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=False),
        sa.Column("shown", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.String(36)),
        sa.Column("decided_at", UTCDateTime()),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    op.create_index("ix_taint_holds_scope", "taint_holds", ["scope", "digest"])
    op.create_index("ix_taint_holds_step", "taint_holds", ["process_run_id", "step_id", "status"])
    op.create_index("ix_taint_holds_status", "taint_holds", ["status", "created_at"])
    op.add_column("taint_findings", sa.Column("verdict", sa.String(10)))
    op.add_column("agent_runs", sa.Column("barrier", sa.String(8)))


def downgrade() -> None:
    op.drop_column("agent_runs", "barrier")
    op.drop_column("taint_findings", "verdict")
    op.drop_table("taint_holds")
