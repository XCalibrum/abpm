# SPDX-License-Identifier: LicenseRef-ABPM
"""widoczność usług, poświadczeń, serwerów MCP i usług wyzwalających

Dotychczasowe wpisy zostają publiczne (wszyscy z nich korzystali), nowe są prywatne.

Revision ID: 0061
Revises: 0060
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None

RESOURCES = ("services", "credentials", "mcp_servers", "trigger_services")


def upgrade() -> None:
    for table in RESOURCES:
        # ADD COLUMN bez przebudowy tabeli (przebudowa przy włączonych kluczach obcych kasuje wiersze zależne)
        op.add_column(
            table,
            sa.Column("visibility", sa.String(length=8), nullable=False, server_default="private"),
        )
        op.create_index(f"ix_{table}_visibility", table, ["visibility"], unique=False)
        op.execute(f"UPDATE {table} SET visibility = 'public'")


def downgrade() -> None:
    for table in RESOURCES:
        op.drop_index(f"ix_{table}_visibility", table_name=table)
        op.drop_column(table, "visibility")
