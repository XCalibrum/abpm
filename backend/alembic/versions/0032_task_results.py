# SPDX-License-Identifier: LicenseRef-ABPM
"""wyniki zadań: migawka formularza z wartościami po kroku „Podgląd i akceptacja”

Revision ID: 0032
Revises: 0031
Create Date: 2026-11-24
"""

from __future__ import annotations

import app.core.db
import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "task_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("step_id", sa.String(40), nullable=False),
        sa.Column("process_name", sa.String(120), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("form", sa.JSON(), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("read_at", app.core.db.UTCDateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_task_results_owner_id", "task_results", ["owner_id"])
    op.create_index("ix_task_results_run_id", "task_results", ["run_id"])
    op.create_index("ix_task_results_owner", "task_results", ["owner_id", "created_at"])


def downgrade() -> None:
    op.drop_table("task_results")
