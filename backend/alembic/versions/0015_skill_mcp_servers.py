# SPDX-License-Identifier: LicenseRef-ABPM
"""skills_require_mcp_servers

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-23
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("library_skills") as batch_op:
        batch_op.add_column(sa.Column("mcp_servers", sa.JSON(), nullable=True))
    op.execute("UPDATE library_skills SET mcp_servers = '[]' WHERE mcp_servers IS NULL")
    with op.batch_alter_table("library_skills") as batch_op:
        batch_op.alter_column("mcp_servers", existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("library_skills") as batch_op:
        batch_op.drop_column("mcp_servers")
