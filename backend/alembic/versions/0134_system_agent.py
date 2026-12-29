# SPDX-License-Identifier: LicenseRef-ABPM
"""agent systemowy (np. pomocnik stron): ukryty w katalogu agentów

Revision ID: 0134
Revises: 0133
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0134"
down_revision = "0133"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.add_column(sa.Column("system_key", sa.String(length=40), nullable=True))
        batch.create_index("ix_agents_system_key", ["system_key"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.drop_index("ix_agents_system_key")
        batch.drop_column("system_key")
