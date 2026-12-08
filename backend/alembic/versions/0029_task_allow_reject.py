# SPDX-License-Identifier: LicenseRef-ABPM
"""zadanie podglądu: czy można odrzucić

Revision ID: 0029
Revises: 0028
Create Date: 2026-11-23
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "human_tasks",
        sa.Column("allow_reject", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    with op.batch_alter_table("human_tasks") as batch_op:
        batch_op.drop_column("allow_reject")
