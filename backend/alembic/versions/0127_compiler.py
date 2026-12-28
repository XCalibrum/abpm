# SPDX-License-Identifier: LicenseRef-ABPM
"""Kompilator w cieniu: ślady kroków agenta i programy.

Revision ID: 0127
Revises: 0126
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.core.db import UTCDateTime

revision = "0127"
down_revision = "0126"
branch_labels = None
depends_on = None


def _ref(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [target], ondelete="CASCADE")


def upgrade() -> None:
    op.create_table(
        "compiler_traces",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=40), nullable=False),
        sa.Column("shape", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("output", sa.JSON(), nullable=False),
        sa.Column("tokens", sa.Integer(), nullable=False),
        sa.Column("shadow", sa.String(length=8), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        _ref("process_id", "processes.id"),
        _ref("run_id", "process_runs.id"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_compiler_traces_group",
        "compiler_traces",
        ["process_id", "version", "step_id", "shape"],
    )
    op.create_index("ix_compiler_traces_run_id", "compiler_traces", ["run_id"])
    op.create_table(
        "compiler_programs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("step_id", sa.String(length=40), nullable=False),
        sa.Column("shape", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("script", sa.Text(), nullable=False),
        sa.Column("guards", sa.JSON(), nullable=False),
        sa.Column("learned_from", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        _ref("process_id", "processes.id"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("process_id", "version", "step_id", "shape"),
    )


def downgrade() -> None:
    op.drop_table("compiler_programs")
    op.drop_table("compiler_traces")
