# SPDX-License-Identifier: LicenseRef-ABPM
"""child agent: parent_id i overrides

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # istniejący agenci: bez rodzica i bez nadpisań (pełna, niezależna konfiguracja); wersje bez zmian.
    # ADD COLUMN bez przebudowy tabeli — przebudowa `agents` skasowałaby wersje i pamięć (ON DELETE CASCADE).
    op.add_column("agents", sa.Column("overrides", sa.JSON(), nullable=False, server_default="{}"))
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            "ALTER TABLE agents ADD COLUMN parent_id VARCHAR(36) CONSTRAINT fk_agents_parent_id_agents "
            "REFERENCES agents (id) ON DELETE RESTRICT"
        )
    else:
        op.add_column("agents", sa.Column("parent_id", sa.String(length=36), nullable=True))
        op.create_foreign_key(
            "fk_agents_parent_id_agents",
            "agents",
            "agents",
            ["parent_id"],
            ["id"],
            ondelete="RESTRICT",
        )
    op.create_index("ix_agents_parent_id", "agents", ["parent_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("agents", schema=None) as batch_op:
        batch_op.drop_index("ix_agents_parent_id")
        batch_op.drop_column("parent_id")
        batch_op.drop_column("overrides")
