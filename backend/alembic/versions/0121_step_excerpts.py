# SPDX-License-Identifier: LicenseRef-ABPM
"""Pelne tresci skrocone w poleceniu kroku, do doczytania przez agenta.

Revision ID: 0121
Revises: 0120
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0121"
down_revision = "0120"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "process_excerpt_texts",
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["process_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("run_id", "digest"),
    )
    op.create_table(
        "process_step_excerpts",
        sa.Column("step_run_id", sa.String(36), nullable=False),
        sa.Column("part", sa.String(60), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["process_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("step_run_id", "part"),
    )
    op.create_index("ix_process_step_excerpts_run_id", "process_step_excerpts", ["run_id"])


def downgrade() -> None:
    op.drop_table("process_step_excerpts")
    op.drop_table("process_excerpt_texts")
