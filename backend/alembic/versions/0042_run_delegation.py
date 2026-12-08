# SPDX-License-Identifier: LicenseRef-ABPM
"""przebiegi powiązane z rodzicem (delegacja do sub-agentów)

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("parent_run_id", sa.String(length=36), nullable=True))
        batch.add_column(
            sa.Column("depth", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(sa.Column("delegation_task", sa.Text(), nullable=True))
        batch.create_foreign_key(
            op.f("fk_agent_runs_parent_run_id_agent_runs"),
            "agent_runs",
            ["parent_run_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("ix_agent_runs_parent", ["parent_run_id"])


def downgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_index("ix_agent_runs_parent")
        batch.drop_constraint(op.f("fk_agent_runs_parent_run_id_agent_runs"), type_="foreignkey")
        batch.drop_column("delegation_task")
        batch.drop_column("depth")
        batch.drop_column("parent_run_id")
