# SPDX-License-Identifier: LicenseRef-ABPM
"""result_digest

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-02 12:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.add_column(sa.Column("headline", sa.String(length=200), server_default="", nullable=False))
        batch.add_column(sa.Column("summary", sa.Text(), server_default="", nullable=False))
        batch.add_column(sa.Column("highlights", sa.JSON(), server_default="[]", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.drop_column("highlights")
        batch.drop_column("summary")
        batch.drop_column("headline")
