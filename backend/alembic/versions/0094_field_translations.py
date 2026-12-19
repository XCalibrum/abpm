# SPDX-License-Identifier: LicenseRef-ABPM
"""Wartości pól w innych językach: field_translations.

Revision ID: 0094
Revises: 0093
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0094"
down_revision = "0093"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "field_translations",
        sa.Column("ref", sa.String(length=200), primary_key=True),
        sa.Column("locale", sa.String(length=16), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("field_translations")
