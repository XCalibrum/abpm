# SPDX-License-Identifier: LicenseRef-ABPM
"""Bramka równoległa: blokady rekordów i dziennik cofania zapisów.

Revision ID: 0105
Revises: 0104
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0105"
down_revision = "0104"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "record_locks",
        sa.Column("record_id", sa.String(36), primary_key=True),
        sa.Column("object_id", sa.String(36), nullable=False),
        sa.Column("scope_run_id", sa.String(36), nullable=False),
        sa.Column("fork_id", sa.String(40), nullable=False),
        sa.Column("owner_run_id", sa.String(36), nullable=False),
        sa.Column("holder", sa.String(200), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    op.create_index("ix_record_locks_scope_run_id", "record_locks", ["scope_run_id"])
    op.create_table(
        "run_write_journal",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("scope_run_id", sa.String(36), nullable=False),
        sa.Column("fork_id", sa.String(40), nullable=False),
        sa.Column("branch_run_id", sa.String(36), nullable=False),
        sa.Column("object_id", sa.String(36), nullable=False),
        sa.Column("record_id", sa.String(36), nullable=False),
        sa.Column("op", sa.String(8), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("def_version", sa.Integer(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )
    op.create_index("ix_run_write_journal_scope_run_id", "run_write_journal", ["scope_run_id"])


def downgrade() -> None:
    op.drop_table("run_write_journal")
    op.drop_table("record_locks")
