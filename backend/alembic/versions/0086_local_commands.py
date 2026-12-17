# SPDX-License-Identifier: LicenseRef-ABPM
"""Komendy lokalne dozwolone dla agentów (tabela local_commands).

Revision ID: 0086
Revises: 0085
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0086"
down_revision = "0085"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "local_commands",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("spec", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.String(80)),
    )


def downgrade() -> None:
    op.drop_table("local_commands")
