# SPDX-License-Identifier: LicenseRef-ABPM
"""Dostęp wskazanych użytkowników do prywatnych zasobów (resource_shares).

Revision ID: 0079
Revises: 0078
"""

import sqlalchemy as sa
from alembic import op

revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource_shares",
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("resource_id", "user_id"),
    )
    op.create_index("ix_resource_shares_user", "resource_shares", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_resource_shares_user", table_name="resource_shares")
    op.drop_table("resource_shares")
