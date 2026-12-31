# SPDX-License-Identifier: LicenseRef-ABPM
"""Udostępnianie obiektów: widoczność. Obiekty sprzed tej wersji zostają publiczne, nowe są prywatne.

Revision ID: 0148
Revises: 0147
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0148"
down_revision = "0147"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.add_column(
            sa.Column("visibility", sa.String(length=8), server_default="private", nullable=False)
        )
        batch.create_index("ix_object_defs_visibility", ["visibility"])
    op.execute("UPDATE object_defs SET visibility = 'public'")


def downgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.drop_index("ix_object_defs_visibility")
        batch.drop_column("visibility")
