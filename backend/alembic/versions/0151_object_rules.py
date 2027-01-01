# SPDX-License-Identifier: LicenseRef-ABPM
"""Reguły walidacji obiektu.

Revision ID: 0151
Revises: 0150
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0151"
down_revision = "0150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("object_defs", sa.Column("rules", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("object_defs", "rules")
