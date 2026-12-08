# SPDX-License-Identifier: LicenseRef-ABPM
"""obiekty i strony: szkic i publikacja (published_version, kopia opublikowanej treści, notatka do wersji)

Revision ID: 0040
Revises: 0039
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

#: (tabela, kolumna treści, kolumna kopii opublikowanej, tabela wersji)
TARGETS = (
    ("object_defs", "fields", "published_fields", "object_def_versions"),
    ("pages", "components", "published_components", "page_versions"),
)


def _has(table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    for table, content, copy, versions in TARGETS:
        if not _has(table, "published_version"):
            op.add_column(table, sa.Column("published_version", sa.Integer(), nullable=True))
        if not _has(table, copy):
            op.add_column(table, sa.Column(copy, sa.JSON(), nullable=True))
        if not _has(versions, "note"):
            op.add_column(versions, sa.Column("note", sa.Text(), nullable=False, server_default=""))
        # istniejące elementy są opublikowane w aktualnej wersji
        op.execute(f"UPDATE {table} SET published_version = version, {copy} = {content}")  # noqa: S608


def downgrade() -> None:
    for table, _content, copy, versions in TARGETS:
        with op.batch_alter_table(versions) as batch_op:
            batch_op.drop_column("note")
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column(copy)
            batch_op.drop_column("published_version")
