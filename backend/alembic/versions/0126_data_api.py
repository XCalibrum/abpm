# SPDX-License-Identifier: LicenseRef-ABPM
"""API danych: przełącznik API na obiekcie i klienci client credentials.

Revision ID: 0126
Revises: 0125
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.core.db import UTCDateTime

revision = "0126"
down_revision = "0125"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "object_defs",
        sa.Column("api_enabled", sa.Boolean(), server_default="0", nullable=False),
    )
    op.create_table(
        "ext_api_clients",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("client_id", sa.String(length=60), nullable=False),
        sa.Column("secret_hash", sa.String(length=64), nullable=False),
        sa.Column("object_ids", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("last_used_at", UTCDateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
        sa.UniqueConstraint("client_id"),
    )


def downgrade() -> None:
    op.drop_table("ext_api_clients")
    with op.batch_alter_table("object_defs") as batch:
        batch.drop_column("api_enabled")
