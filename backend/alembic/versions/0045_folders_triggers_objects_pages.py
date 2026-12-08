# SPDX-License-Identifier: LicenseRef-ABPM
"""foldery dla usług wyzwalających, obiektów i stron

Revision ID: 0045
Revises: 0044
Create Date: 2026-11-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None

RESOURCES = ("trigger_services", "object_defs", "pages")


def upgrade() -> None:
    for table in RESOURCES:
        # ADD COLUMN bez przebudowy tabeli (przebudowa przy włączonych kluczach obcych kasuje wiersze zależne)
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


def downgrade() -> None:
    for table in RESOURCES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_index(f"ix_{table}_folder_id")
            batch_op.drop_column("folder_id")
