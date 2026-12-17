# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka zdjęć (image_library).

Revision ID: 0076
Revises: 0075
"""

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0076"
down_revision = "0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "image_library",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=40), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("owner", sa.String(length=80), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_library")),
    )
    op.create_index(op.f("ix_image_library_owner"), "image_library", ["owner"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_image_library_owner"), table_name="image_library")
    op.drop_table("image_library")
