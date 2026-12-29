# SPDX-License-Identifier: LicenseRef-ABPM
"""podstrony: strona nadrzędna i widoczność w menu strony

Revision ID: 0132
Revises: 0131
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0132"
down_revision = "0131"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pages") as batch:
        batch.add_column(sa.Column("parent_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("in_menu", sa.Boolean(), server_default="1", nullable=False))
        batch.create_index("ix_pages_parent_id", ["parent_id"])


def downgrade() -> None:
    with op.batch_alter_table("pages") as batch:
        batch.drop_index("ix_pages_parent_id")
        batch.drop_column("in_menu")
        batch.drop_column("parent_id")
