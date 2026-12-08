# SPDX-License-Identifier: LicenseRef-ABPM
"""przepustka MCP: inicjator przebiegu (narzędzia Budowniczego działają z jego uprawnieniami)

Revision ID: 0030
Revises: 0029
Create Date: 2026-11-23
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mcp_grants", sa.Column("user_id", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("mcp_grants") as batch_op:
        batch_op.drop_column("user_id")
