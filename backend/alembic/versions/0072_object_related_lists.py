# SPDX-License-Identifier: LicenseRef-ABPM
"""listy powiązane na widoku rekordu

Revision ID: 0072
Revises: 0071
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0072"
down_revision = "0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "object_related_lists",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("object_id", sa.String(length=36), nullable=False),
        sa.Column("child_object_id", sa.String(length=36), nullable=False),
        sa.Column("field_key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("run_action", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["object_id"], ["object_defs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["child_object_id"], ["object_defs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_id", "name"),
    )
    op.create_index("ix_object_related_lists_object_id", "object_related_lists", ["object_id"])
    op.create_index(
        "ix_object_related_lists_child_object_id", "object_related_lists", ["child_object_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_object_related_lists_child_object_id", table_name="object_related_lists")
    op.drop_index("ix_object_related_lists_object_id", table_name="object_related_lists")
    op.drop_table("object_related_lists")
