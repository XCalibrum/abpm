# SPDX-License-Identifier: LicenseRef-ABPM
"""Bramka równoległa: przebiegi gałęzi i kroki unieważnione przy wznowieniu.

Revision ID: 0104
Revises: 0103
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0104"
down_revision = "0103"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("process_runs", sa.Column("parent_run_id", sa.String(36), nullable=True))
    op.add_column("process_runs", sa.Column("branch_of", sa.String(40), nullable=True))
    op.add_column("process_runs", sa.Column("branch_index", sa.Integer(), nullable=True))
    op.add_column("process_runs", sa.Column("branch_name", sa.String(160), nullable=True))
    op.create_index("ix_process_runs_parent_run_id", "process_runs", ["parent_run_id"])
    op.add_column(
        "process_step_runs",
        sa.Column("voided", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("process_step_runs", "voided")
    op.drop_index("ix_process_runs_parent_run_id", "process_runs")
    for column in ("branch_name", "branch_index", "branch_of", "parent_run_id"):
        op.drop_column("process_runs", column)
