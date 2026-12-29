# SPDX-License-Identifier: LicenseRef-ABPM
"""guests: one time codes, guest sessions, access settings

Revision ID: 0141
Revises: 0140
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0141"
down_revision = "0140"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guest_access",
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject_id", sa.String(36), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("kind", "subject_id"),
    )
    op.create_table(
        "guests",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject_id", sa.String(36), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("language", sa.String(12), nullable=False),
        sa.Column("record_id", sa.String(36), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=True),
        sa.Column("code_sealed", sa.String(200), nullable=True),
        sa.Column("code_expires_at", UTCDateTime(), nullable=True),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("locked_until", UTCDateTime(), nullable=True),
        sa.Column("last_login_at", UTCDateTime(), nullable=True),
        sa.Column("send_state", sa.String(8), nullable=False),
        sa.Column("send_due_at", UTCDateTime(), nullable=True),
        sa.Column("send_tries", sa.Integer(), nullable=False),
        sa.Column("send_error", sa.String(300), nullable=False),
        sa.Column("send_requested_at", UTCDateTime(), nullable=True),
        sa.Column("sent_at", UTCDateTime(), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "subject_id", "email", name="uq_guests_email"),
    )
    op.create_index("ix_guests_send_due", "guests", ["send_due_at"])
    op.create_table(
        "guest_sessions",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("guest_id", sa.String(36), nullable=False),
        sa.Column("expires_at", UTCDateTime(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["guest_id"], ["guests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_guest_sessions_guest_id", "guest_sessions", ["guest_id"])
    op.create_index("ix_guest_sessions_expires_at", "guest_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_table("guest_sessions")
    op.drop_table("guests")
    op.drop_table("guest_access")
