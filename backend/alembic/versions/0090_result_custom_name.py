# SPDX-License-Identifier: LicenseRef-ABPM
"""Własna nazwa i opis wyniku zadania (task_results.custom_name, custom_note).

Revision ID: 0090
Revises: 0089
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0090"
down_revision = "0089"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.add_column(sa.Column("custom_name", sa.String(length=200), server_default="", nullable=False))
        batch.add_column(sa.Column("custom_note", sa.Text(), server_default="", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.drop_column("custom_note")
        batch.drop_column("custom_name")
