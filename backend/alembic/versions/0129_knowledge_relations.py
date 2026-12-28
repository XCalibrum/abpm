# SPDX-License-Identifier: LicenseRef-ABPM
"""Powiązania wiedzy z tym, co z niej powstało.

Revision ID: 0129
Revises: 0128
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.core.db import UTCDateTime

revision = "0129"
down_revision = "0128"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_relations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "knowledge_id",
            sa.String(36),
            sa.ForeignKey("library_knowledge.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_ref", sa.String(1000), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("value", sa.String(2000), nullable=False),
        sa.Column("value_key", sa.String(300), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("origin", sa.String(8), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("agent_id", sa.String(36), nullable=True),
        sa.Column("run_id", sa.String(36), nullable=True),
        sa.Column("limited_to", sa.String(36), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
    )
    op.create_index(
        "ix_knowledge_relations_source", "knowledge_relations", ["knowledge_id", "created_at"]
    )
    op.create_index("ix_knowledge_relations_value", "knowledge_relations", ["value_key"])
    op.create_table(
        "knowledge_restricted_runs",
        sa.Column("run_id", sa.String(36), primary_key=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("knowledge_restricted_runs")
    op.drop_table("knowledge_relations")
