# SPDX-License-Identifier: LicenseRef-ABPM
"""guests: kto i kiedy zmienił gościa oraz grupę

Revision ID: 0145
Revises: 0143
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0145"
down_revision = "0143"
branch_labels = None
depends_on = None

TABLES = ("guest_people", "guest_groups")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("updated_by", sa.String(36), nullable=True))
        op.add_column(table, sa.Column("updated_at", UTCDateTime(), nullable=True))
        # dotychczasowe wpisy: ostatnia zmiana to utworzenie
        op.execute(f"UPDATE {table} SET updated_at = created_at, updated_by = created_by")  # noqa: S608 (stałe nazwy tabel)
        with op.batch_alter_table(table) as batch:
            batch.alter_column("updated_at", existing_type=UTCDateTime(), nullable=False)


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("updated_at")
            batch.drop_column("updated_by")
