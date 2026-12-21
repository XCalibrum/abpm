# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacze rekordów (tabele object_record_triggers i object_record_trigger_runs).

Revision ID: 0097
Revises: 0096
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0097"
down_revision = "0096"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "object_record_triggers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "object_id",
            sa.String(36),
            sa.ForeignKey("object_defs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("event", sa.String(10), nullable=False),
        sa.Column("process_id", sa.String(36), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("condition", sa.JSON(), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("object_id", "label"),
    )
    op.create_index(
        "ix_object_record_triggers_object_id", "object_record_triggers", ["object_id"]
    )
    op.create_index(
        "ix_object_record_triggers_process_id", "object_record_triggers", ["process_id"]
    )
    op.create_table(
        "object_record_trigger_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "trigger_id",
            sa.String(36),
            sa.ForeignKey("object_record_triggers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("record_id", sa.String(36), nullable=False),
        sa.Column("event", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=True),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_object_record_trigger_runs_trigger_id", "object_record_trigger_runs", ["trigger_id"]
    )
    op.create_index(
        "ix_object_record_trigger_runs_run_id", "object_record_trigger_runs", ["run_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_object_record_trigger_runs_run_id", "object_record_trigger_runs")
    op.drop_index("ix_object_record_trigger_runs_trigger_id", "object_record_trigger_runs")
    op.drop_table("object_record_trigger_runs")
    op.drop_index("ix_object_record_triggers_process_id", "object_record_triggers")
    op.drop_index("ix_object_record_triggers_object_id", "object_record_triggers")
    op.drop_table("object_record_triggers")
