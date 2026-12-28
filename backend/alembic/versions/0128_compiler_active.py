# SPDX-License-Identifier: LicenseRef-ABPM
"""Kompilator, etap 3: program włączony zamiast agenta.

Revision ID: 0128
Revises: 0127
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0128"
down_revision = "0127"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compiler_programs", sa.Column("active", sa.Boolean(), server_default="0", nullable=False)
    )
    op.add_column(
        "compiler_programs", sa.Column("used", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "compiler_programs", sa.Column("keys", sa.JSON(), server_default="[]", nullable=False)
    )


def downgrade() -> None:
    with op.batch_alter_table("compiler_programs") as batch:
        batch.drop_column("keys")
        batch.drop_column("used")
        batch.drop_column("active")
