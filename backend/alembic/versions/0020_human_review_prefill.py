# SPDX-License-Identifier: LicenseRef-ABPM
"""zadania człowieka: wypełnienie formularza podglądu

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("human_tasks") as batch_op:
        batch_op.add_column(sa.Column("prefill", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("undecided", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    with op.batch_alter_table("human_tasks") as batch_op:
        batch_op.drop_column("undecided")
        batch_op.drop_column("prefill")
