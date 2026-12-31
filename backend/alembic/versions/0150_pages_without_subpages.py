# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony bez podstron: menu między stronami robi się elementem ``navbar``.

Znika strona nadrzędna, widoczność w menu i dziedziczenie stylu (``style_inherit`` w zapisanych komponentach).

Revision ID: 0150
Revises: 0149
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0150"
down_revision = "0149"
branch_labels = None
depends_on = None

_TABLES = {"pages": ("components", "published_components"), "page_versions": ("components",)}


def upgrade() -> None:
    bind = op.get_bind()
    for name, columns in _TABLES.items():
        table = sa.table(
            name, sa.column("id", sa.String), *(sa.column(c, sa.JSON) for c in columns)
        )
        for row in bind.execute(sa.select(table)).mappings().all():
            changed = {
                c: [{k: v for k, v in item.items() if k != "style_inherit"} for item in row[c]]
                for c in columns
                if row[c] and any("style_inherit" in item for item in row[c])
            }
            if changed:
                bind.execute(table.update().where(table.c.id == row["id"]).values(**changed))
    with op.batch_alter_table("pages") as batch:
        batch.drop_index("ix_pages_parent_id")
        batch.drop_column("parent_id")
        batch.drop_column("in_menu")


def downgrade() -> None:
    with op.batch_alter_table("pages") as batch:
        batch.add_column(sa.Column("parent_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("in_menu", sa.Boolean(), server_default="1", nullable=False))
        batch.create_index("ix_pages_parent_id", ["parent_id"])
