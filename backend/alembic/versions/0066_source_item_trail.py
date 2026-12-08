# SPDX-License-Identifier: LicenseRef-ABPM
"""ścieżka w drzewie źródła przy pozycji

Revision ID: 0066
Revises: 0065
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "source_items", sa.Column("trail", sa.JSON(), nullable=False, server_default="[]")
    )


def downgrade() -> None:
    with op.batch_alter_table("source_items") as batch:
        batch.drop_column("trail")
