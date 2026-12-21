# SPDX-License-Identifier: LicenseRef-ABPM
"""Pakiety MCP: tabela zaimportowanych pakietów i powiązanie serwera z pakietem katalogu.

Revision ID: 0101
Revises: 0100
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0101"
down_revision = "0100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_packages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("doc", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    with op.batch_alter_table("mcp_servers", schema=None) as batch_op:
        batch_op.add_column(sa.Column("package_slug", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("package_version", sa.String(length=32), nullable=True))
        batch_op.create_index(batch_op.f("ix_mcp_servers_package_slug"), ["package_slug"])


def downgrade() -> None:
    with op.batch_alter_table("mcp_servers", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mcp_servers_package_slug"))
        batch_op.drop_column("package_version")
        batch_op.drop_column("package_slug")
    op.drop_table("mcp_packages")
