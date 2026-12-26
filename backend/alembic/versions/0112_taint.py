# SPDX-License-Identifier: LicenseRef-ABPM
"""Etykiety pochodzenia danych: przebieg agenta, rekord obiektu i obserwacje obcych argumentow sterujacych.

Revision ID: 0112
Revises: 0111
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0112"
down_revision = "0111"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("taint", sa.String(10), nullable=True))
    op.add_column("agent_runs", sa.Column("taint_sources", sa.JSON(), nullable=True))
    op.add_column("object_records", sa.Column("taint", sa.String(10), nullable=True))
    op.create_table(
        "taint_findings",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("agent_run_id", sa.String(36), nullable=True),
        sa.Column("process_run_id", sa.String(36), nullable=True),
        sa.Column("process_id", sa.String(36), nullable=True),
        sa.Column("process_name", sa.String(120), nullable=True),
        sa.Column("step_id", sa.String(40), nullable=True),
        sa.Column("step_title", sa.String(160), nullable=True),
        sa.Column("via", sa.String(8), nullable=False),
        sa.Column("service_id", sa.String(36), nullable=True),
        sa.Column("service_name", sa.String(200), nullable=False),
        sa.Column("tool", sa.String(160), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("argument", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["process_run_id"], ["process_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_taint_findings_process_run", "taint_findings", ["process_run_id", "created_at"]
    )
    op.create_index("ix_taint_findings_agent_run", "taint_findings", ["agent_run_id", "created_at"])
    op.create_index("ix_taint_findings_created", "taint_findings", ["created_at"])


def downgrade() -> None:
    op.drop_table("taint_findings")
    op.drop_column("object_records", "taint")
    op.drop_column("agent_runs", "taint_sources")
    op.drop_column("agent_runs", "taint")
