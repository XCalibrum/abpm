# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto nadal dostep do zasobu (osobie albo grupie).

Revision ID: 0120
Revises: 0119
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0120"
down_revision = "0119"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # nadania sprzed tej wersji nie mają autora, data (created_at) już jest
    op.add_column("resource_shares", sa.Column("granted_by", sa.String(36), nullable=True))
    op.add_column("resource_group_shares", sa.Column("granted_by", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("resource_group_shares") as batch:
        batch.drop_column("granted_by")
    with op.batch_alter_table("resource_shares") as batch:
        batch.drop_column("granted_by")
