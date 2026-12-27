# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozwidlenie sesji agenta (fork_self): sesja, z której powstała kopia.

Revision ID: 0125
Revises: 0124
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0125"
down_revision = "0124"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("forked_from", sa.String(length=36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_column("forked_from")
