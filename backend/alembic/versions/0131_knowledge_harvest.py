# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent powiązań wiedzy: czego przebiegi użyły z wiedzy i które prace już przeczytano.

Revision ID: 0131
Revises: 0130
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.core.db import UTCDateTime

revision = "0131"
down_revision = "0130"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_uses",
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("knowledge_id", sa.String(36), nullable=False),
        sa.Column("document_ref", sa.String(2000), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["knowledge_id"], ["library_knowledge.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("run_id", "knowledge_id", "document_ref"),
    )
    op.create_index("ix_knowledge_uses_created", "knowledge_uses", ["created_at"])
    op.create_table(
        "knowledge_harvests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("unit_kind", sa.String(16), nullable=False),
        sa.Column("unit_id", sa.String(36), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("mark", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("added", sa.Integer(), nullable=False),
        sa.Column("keys", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(300), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.UniqueConstraint("unit_kind", "unit_id", name="uq_knowledge_harvests_unit"),
    )
    op.create_index("ix_knowledge_harvests_updated", "knowledge_harvests", ["updated_at"])


def downgrade() -> None:
    op.drop_table("knowledge_harvests")
    op.drop_table("knowledge_uses")
