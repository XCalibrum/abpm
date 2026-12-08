# SPDX-License-Identifier: LicenseRef-ABPM
"""twórca i ostatni edytujący na elementach konfiguracji (created_by, updated_by, updated_at)

Revision ID: 0038
Revises: 0037
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

#: tabela -> czy ma już ``updated_at``
TABLES: dict[str, bool] = {
    "agents": True,
    "library_skills": True,
    "library_knowledge": True,
    "processes": True,
    "services": True,
    "object_defs": True,
    "pages": True,
    "mcp_servers": False,
    "credentials": False,
    "trigger_services": False,
    "folders": False,
}


def _has(table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # bez klucza obcego: w SQLite dodanie go wymaga przebudowy tabeli, która przy włączonych kluczach kasuje powiązane wiersze
    for table, has_updated_at in TABLES.items():
        for column in ("created_by", "updated_by"):
            if not _has(table, column):  # SQLite nie cofa DDL, więc ponowienie po przerwaniu jest bezpieczne
                op.add_column(table, sa.Column(column, sa.String(36), nullable=True))
        if not has_updated_at and not _has(table, "updated_at"):
            op.add_column(
                table,
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    nullable=False,
                    server_default="1970-01-01 00:00:00",
                ),
            )
            op.execute(f"UPDATE {table} SET updated_at = created_at")  # noqa: S608 — stałe nazwy tabel
        # wcześniej twórcą i edytującym był właściciel
        op.execute(f"UPDATE {table} SET created_by = owner_id, updated_by = owner_id")  # noqa: S608


def downgrade() -> None:
    for table, has_updated_at in TABLES.items():
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("updated_by")
            batch_op.drop_column("created_by")
            if not has_updated_at:
                batch_op.drop_column("updated_at")
