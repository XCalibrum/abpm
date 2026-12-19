# SPDX-License-Identifier: LicenseRef-ABPM
"""Języki UI i nadpisania tłumaczeń: ui_languages, ui_translations.

Revision ID: 0093
Revises: 0092
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0093"
down_revision = "0092"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ui_languages",
        sa.Column("code", sa.String(length=16), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("builtin", sa.Boolean(), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=True),
    )
    op.create_table(
        "ui_translations",
        sa.Column("locale", sa.String(length=16), primary_key=True),
        sa.Column("key", sa.String(length=200), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ui_translations")
    op.drop_table("ui_languages")
