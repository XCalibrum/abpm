# SPDX-License-Identifier: LicenseRef-ABPM
"""asystent zadania manualnego: agent, szkic odpowiedzi i rozmowa przy zadaniu

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("human_tasks") as batch:
        batch.add_column(sa.Column("assistant", sa.JSON(), nullable=False, server_default="{}"))
        batch.add_column(sa.Column("draft", sa.JSON(), nullable=False, server_default="{}"))
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("task_id", sa.String(length=36), nullable=True))
        batch.create_index("ix_conversations_task_id", ["task_id"])


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_index("ix_conversations_task_id")
        batch.drop_column("task_id")
    with op.batch_alter_table("human_tasks") as batch:
        batch.drop_column("draft")
        batch.drop_column("assistant")
