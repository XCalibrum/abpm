# SPDX-License-Identifier: LicenseRef-ABPM
"""rejestr elementów utworzonych w rozmowie przez agenta-przewodnika

Revision ID: 0043
Revises: 0042
Create Date: 2026-11-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "builder_session_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("link", sa.String(length=300), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("deleted_at", UTCDateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_builder_session_items")),
    )
    op.create_index(
        "ix_builder_session_items_item",
        "builder_session_items",
        ["conversation_id", "resource_type", "resource_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_builder_session_items_item", table_name="builder_session_items")
    op.drop_table("builder_session_items")
