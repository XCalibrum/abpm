# SPDX-License-Identifier: LicenseRef-ABPM
"""Autonomia zarabiana, etap 1: przewidywania zapisane przed decyzja i kroki obowiazkowe dla czlowieka.

Revision ID: 0116
Revises: 0115
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0116"
down_revision = "0115"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "autonomy_predictions",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("step_id", sa.String(length=40), nullable=False),
        sa.Column("fingerprint", sa.String(length=32), nullable=False),
        sa.Column("predicted", sa.String(length=12), nullable=True),
        sa.Column("baseline", sa.String(length=12), nullable=True),
        sa.Column("rule", sa.JSON(), nullable=False),
        sa.Column("learned_from", sa.Integer(), nullable=False),
        sa.Column("made_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["human_tasks.id"],
            name=op.f("fk_autonomy_predictions_task_id_human_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", name=op.f("pk_autonomy_predictions")),
    )
    op.create_index(
        "ix_autonomy_predictions_step", "autonomy_predictions", ["process_id", "step_id"]
    )
    op.create_table(
        "autonomy_required_steps",
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("step_id", sa.String(length=40), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["process_id"],
            ["processes.id"],
            name=op.f("fk_autonomy_required_steps_process_id_processes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("process_id", "step_id", name=op.f("pk_autonomy_required_steps")),
    )


def downgrade() -> None:
    op.drop_table("autonomy_required_steps")
    op.drop_index("ix_autonomy_predictions_step", "autonomy_predictions")
    op.drop_table("autonomy_predictions")
