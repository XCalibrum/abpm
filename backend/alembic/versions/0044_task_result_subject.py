# SPDX-License-Identifier: LicenseRef-ABPM
"""powiązanie wyniku zadania z rekordem biznesowym, status i tekst do wyszukiwania

Revision ID: 0044
Revises: 0043
Create Date: 2026-11-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.add_column(sa.Column("subject_object_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("subject_object", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("subject_key", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("subject_value", sa.String(length=200), nullable=True))
        batch.add_column(
            sa.Column("status", sa.String(length=60), nullable=False, server_default="")
        )
        batch.add_column(sa.Column("search_text", sa.Text(), nullable=False, server_default=""))
    op.create_index("ix_task_results_subject", "task_results", ["subject_value"])


def downgrade() -> None:
    op.drop_index("ix_task_results_subject", table_name="task_results")
    with op.batch_alter_table("task_results") as batch:
        for name in (
            "search_text",
            "status",
            "subject_value",
            "subject_key",
            "subject_object",
            "subject_object_id",
        ):
            batch.drop_column(name)
