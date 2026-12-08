# SPDX-License-Identifier: LicenseRef-ABPM
"""foldery, widoczność i tagi procesów oraz agentów

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

RESOURCES = ("processes", "agents")


def upgrade() -> None:
    op.create_table(
        "folders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_folders_owner_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["folders.id"],
            name=op.f("fk_folders_parent_id_folders"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_folders")),
        sa.UniqueConstraint("owner_id", "parent_id", "name", name=op.f("uq_folders_owner_id")),
    )
    with op.batch_alter_table("folders", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_folders_owner_id"), ["owner_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_folders_parent_id"), ["parent_id"], unique=False)
    for table in RESOURCES:
        # istniejące rekordy: prywatne, w katalogu głównym, bez tagów (należą do użytkownika „admin”).
        # Zwykłe ADD COLUMN (bez przebudowy tabeli): w SQLite przebudowa przy włączonych kluczach obcych
        # skasowałaby wiersze tabel zależnych (wersje agentów, pamięć…).
        op.add_column(table, sa.Column("visibility", sa.String(length=8), nullable=False, server_default="private"))
        op.add_column(table, sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"))
        if op.get_bind().dialect.name == "sqlite":
            op.execute(
                f"ALTER TABLE {table} ADD COLUMN folder_id VARCHAR(36) CONSTRAINT fk_{table}_folder_id_folders "
                f"REFERENCES folders (id) ON DELETE SET NULL"
            )
        else:
            op.add_column(table, sa.Column("folder_id", sa.String(length=36), nullable=True))
            op.create_foreign_key(
                f"fk_{table}_folder_id_folders", table, "folders", ["folder_id"], ["id"], ondelete="SET NULL"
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
    with op.batch_alter_table("folders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_folders_parent_id"))
        batch_op.drop_index(batch_op.f("ix_folders_owner_id"))
    op.drop_table("folders")
