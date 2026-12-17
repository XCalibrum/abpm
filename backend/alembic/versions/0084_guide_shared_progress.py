# SPDX-License-Identifier: LicenseRef-ABPM
"""Przewodnik ze wspólnym stanem dla użytkowników z dostępem (guides.shared_progress).

Revision ID: 0084
Revises: 0083
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0084"
down_revision = "0083"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "guides",
        sa.Column("shared_progress", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("guides", "shared_progress")
