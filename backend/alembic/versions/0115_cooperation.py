# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspolpraca: przyjmowanie zadan, obecnosc przy elementach i znacznik zmian.

Revision ID: 0115
Revises: 0114
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0115"
down_revision = "0114"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("human_tasks", sa.Column("claimed_by", sa.String(36), nullable=True))
    op.add_column("human_tasks", sa.Column("claimed_at", app.core.db.UTCDateTime(), nullable=True))
    op.add_column(
        "human_tasks", sa.Column("claim_seen_at", app.core.db.UTCDateTime(), nullable=True)
    )
    op.create_table(
        "element_presence",
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("element_id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("since", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("seen_at", app.core.db.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("kind", "element_id", "user_id"),
    )
    op.create_table(
        "element_changes",
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("element_id", sa.String(36), nullable=False),
        sa.Column("stamp", app.core.db.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("kind", "element_id"),
    )
    op.create_index("ix_element_changes_stamp", "element_changes", ["stamp"])


def downgrade() -> None:
    op.drop_table("element_changes")
    op.drop_table("element_presence")
    op.drop_column("human_tasks", "claim_seen_at")
    op.drop_column("human_tasks", "claimed_at")
    op.drop_column("human_tasks", "claimed_by")
