# SPDX-License-Identifier: LicenseRef-ABPM
"""Dostęp grup użytkowników do prywatnych zasobów (resource_group_shares).

Revision ID: 0083
Revises: 0082
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0083"
down_revision = "0082"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_group_shares",
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["user_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("resource_id", "group_id"),
    )
    op.create_index("ix_resource_group_shares_group", "resource_group_shares", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_resource_group_shares_group", table_name="resource_group_shares")
    op.drop_table("resource_group_shares")
