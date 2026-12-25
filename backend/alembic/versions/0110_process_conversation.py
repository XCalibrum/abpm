# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozmowa przy procesie: czat w edytorze, w ktorym agent zmienia szkic otwartego procesu.

Revision ID: 0110
Revises: 0109
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0110"
down_revision = "0109"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("process_id", sa.String(length=36), nullable=True))
        batch.create_index("ix_conversations_process_id", ["process_id"])


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_index("ix_conversations_process_id")
        batch.drop_column("process_id")
