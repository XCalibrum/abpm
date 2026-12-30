# SPDX-License-Identifier: LicenseRef-ABPM
"""immunity: deletion requests of runs that read outside data

Revision ID: 0143
Revises: 0144
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0143"
down_revision = "0144"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "taint_holds", sa.Column("kind", sa.String(8), nullable=False, server_default="value")
    )
    op.add_column("taint_holds", sa.Column("request", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("taint_holds", sa.Column("outcome", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("taint_holds") as batch:
        batch.drop_column("outcome")
        batch.drop_column("request")
        batch.drop_column("kind")
