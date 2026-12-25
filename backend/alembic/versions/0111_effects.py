# SPDX-License-Identifier: LicenseRef-ABPM
"""Dziennik skutkow: wywolania operacji zapisu uslug z przebiegow agentow i procesow.

Revision ID: 0111
Revises: 0110
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0111"
down_revision = "0110"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "effects",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("process_run_id", sa.String(36), nullable=True),
        sa.Column("step_id", sa.String(40), nullable=True),
        sa.Column("step_title", sa.String(160), nullable=True),
        sa.Column("service_id", sa.String(36), nullable=False),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("effect_class", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("args", sa.Text(), nullable=False),
        sa.Column("args_truncated", sa.Boolean(), nullable=False),
        sa.Column("started_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["process_run_id"], ["process_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_effects_process_run", "effects", ["process_run_id", "started_at"])
    op.create_index("ix_effects_agent_run", "effects", ["agent_run_id", "started_at"])


def downgrade() -> None:
    op.drop_table("effects")
