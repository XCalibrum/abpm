# SPDX-License-Identifier: LicenseRef-ABPM
"""powiązania przebiegów z rekordami obiektów

Revision ID: 0069
Revises: 0068
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0069"
down_revision = "0068"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "process_run_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey("process_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("object_id", sa.String(36), nullable=False),
        sa.Column("record_id", sa.String(36), nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("label", sa.String(160), nullable=False, server_default=""),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_process_run_records_run_id", "process_run_records", ["run_id"])
    op.create_index(
        "ix_run_records_record", "process_run_records", ["object_id", "record_id"]
    )


def downgrade() -> None:
    op.drop_table("process_run_records")
