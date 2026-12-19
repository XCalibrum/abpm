# SPDX-License-Identifier: LicenseRef-ABPM
"""Wielowęzłowość: dzierżawy przebiegów (owner_node, lease_until) i lider pracy w tle (node_leases).

Revision ID: 0091
Revises: 0090
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0091"
down_revision = "0090"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("owner_node", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("lease_until", UTCDateTime(), nullable=True))
        batch.add_column(
            sa.Column("cancel_requested", sa.Boolean(), server_default="0", nullable=False)
        )
    with op.batch_alter_table("process_runs") as batch:
        batch.add_column(sa.Column("owner_node", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("lease_until", UTCDateTime(), nullable=True))
    op.create_table(
        "node_leases",
        sa.Column("name", sa.String(length=40), primary_key=True),
        sa.Column("node_id", sa.String(length=40), nullable=False),
        sa.Column("until", UTCDateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("node_leases")
    with op.batch_alter_table("process_runs") as batch:
        batch.drop_column("lease_until")
        batch.drop_column("owner_node")
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_column("cancel_requested")
        batch.drop_column("lease_until")
        batch.drop_column("owner_node")
