# SPDX-License-Identifier: LicenseRef-ABPM
"""ai_activity

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-02 15:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
import app.core.db


revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("kind", sa.String(length=16), server_default="agent", nullable=False))
        batch.add_column(sa.Column("context_ref", sa.String(length=36), nullable=True))
    # istniejące przebiegi: delegacja, krok procesu (rec_id z kroków), reszta z conversation_id to rozmowa
    op.execute("UPDATE agent_runs SET kind = 'delegation' WHERE parent_run_id IS NOT NULL")
    op.execute(
        "UPDATE agent_runs SET kind = 'process', "
        "context_ref = (SELECT s.run_id FROM process_step_runs s WHERE s.id = agent_runs.conversation_id) "
        "WHERE kind = 'agent' AND conversation_id IN (SELECT id FROM process_step_runs)"
    )
    op.execute("UPDATE agent_runs SET kind = 'chat' WHERE kind = 'agent' AND conversation_id IS NOT NULL")
    op.create_table(
        "ai_calls",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=True),
        sa.Column("context_ref", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("runtime", sa.String(length=32), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_calls_created", "ai_calls", ["created_at"])
    op.create_index("ix_ai_calls_owner_id", "ai_calls", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_calls_owner_id", table_name="ai_calls")
    op.drop_index("ix_ai_calls_created", table_name="ai_calls")
    op.drop_table("ai_calls")
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_column("context_ref")
        batch.drop_column("kind")
