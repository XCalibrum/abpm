# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyniki zadan: wlasne foldery, przeniesienie do folderu innego procesu i wlasna nazwa folderu procesu.

Revision ID: 0109
Revises: 0108
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0109"
down_revision = "0108"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("task_results") as batch:
        batch.add_column(sa.Column("folder_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("shelf", sa.String(120), nullable=True))
        batch.create_index("ix_task_results_folder_id", ["folder_id"])
        batch.create_foreign_key(
            "fk_task_results_folder_id_folders",
            "folders",
            ["folder_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "result_shelves",
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("process_name", sa.String(120), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_id", "process_name"),
    )


def downgrade() -> None:
    op.drop_table("result_shelves")
    with op.batch_alter_table("task_results") as batch:
        batch.drop_constraint("fk_task_results_folder_id_folders", type_="foreignkey")
        batch.drop_index("ix_task_results_folder_id")
        batch.drop_column("shelf")
        batch.drop_column("folder_id")
