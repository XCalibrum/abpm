# SPDX-License-Identifier: LicenseRef-ABPM
"""Limity tokenów: agent_runs.tokens i tabela token_limits.

Revision ID: 0092
Revises: 0091
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0092"
down_revision = "0091"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("tokens", sa.Integer(), server_default="0", nullable=False))
        batch.create_index("ix_agent_runs_owner_created", ["owner_id", "created_at"])
    op.create_table(
        "token_limits",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("scope", sa.String(length=8), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("runtime", sa.String(length=32), nullable=True),
        sa.Column("period", sa.String(length=8), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    op.create_index("ix_token_limits_user", "token_limits", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_token_limits_user", table_name="token_limits")
    op.drop_table("token_limits")
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_index("ix_agent_runs_owner_created")
        batch.drop_column("tokens")
