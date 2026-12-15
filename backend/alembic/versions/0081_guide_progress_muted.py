# SPDX-License-Identifier: LicenseRef-ABPM
"""przewodniki: kroki odznaczone ręcznie

Revision ID: 0081
Revises: 0080
Create Date: 2026-12-15
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0081"
down_revision = "0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("guide_progress") as batch:
        batch.add_column(sa.Column("muted", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    with op.batch_alter_table("guide_progress") as batch:
        batch.drop_column("muted")
