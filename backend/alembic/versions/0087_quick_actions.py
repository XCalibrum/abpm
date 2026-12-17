# SPDX-License-Identifier: LicenseRef-ABPM
"""Szybkie akcje obiektów (tabela object_quick_actions).

Revision ID: 0087
Revises: 0086
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0087"
down_revision = "0086"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "object_quick_actions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "object_id",
            sa.String(36),
            sa.ForeignKey("object_defs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("icon", sa.String(30), nullable=False),
        sa.Column("process_id", sa.String(36), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("visibility", sa.JSON(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("object_id", "label"),
    )
    op.create_index("ix_object_quick_actions_object_id", "object_quick_actions", ["object_id"])
    op.create_index("ix_object_quick_actions_process_id", "object_quick_actions", ["process_id"])


def downgrade() -> None:
    op.drop_index("ix_object_quick_actions_process_id", "object_quick_actions")
    op.drop_index("ix_object_quick_actions_object_id", "object_quick_actions")
    op.drop_table("object_quick_actions")
