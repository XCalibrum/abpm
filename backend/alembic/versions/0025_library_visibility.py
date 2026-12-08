# SPDX-License-Identifier: LicenseRef-ABPM
"""skille i wiedza: widoczność, folder i tagi

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

RESOURCES = ("library_skills", "library_knowledge")


def upgrade() -> None:
    for table in RESOURCES:
        # ADD COLUMN bez przebudowy tabeli (przebudowa przy włączonych kluczach obcych kasuje wiersze zależne)
        op.add_column(
            table,
            sa.Column("visibility", sa.String(length=8), nullable=False, server_default="private"),
        )
        op.add_column(table, sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
        if op.get_bind().dialect.name == "sqlite":
            op.execute(
                f"ALTER TABLE {table} ADD COLUMN folder_id VARCHAR(36) CONSTRAINT fk_{table}_folder_id_folders "
                f"REFERENCES folders (id) ON DELETE SET NULL"
            )
        else:
            op.add_column(table, sa.Column("folder_id", sa.String(length=36), nullable=True))
            op.create_foreign_key(
                f"fk_{table}_folder_id_folders",
                table,
                "folders",
                ["folder_id"],
                ["id"],
                ondelete="SET NULL",
            )
        op.create_index(f"ix_{table}_folder_id", table, ["folder_id"], unique=False)
        op.create_index(f"ix_{table}_visibility", table, ["visibility"], unique=False)


def downgrade() -> None:
    for table in RESOURCES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(f"ix_{table}_visibility")
            batch_op.drop_index(f"ix_{table}_folder_id")
            batch_op.drop_column("tags")
            batch_op.drop_column("folder_id")
            batch_op.drop_column("visibility")
