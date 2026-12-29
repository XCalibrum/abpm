# SPDX-License-Identifier: LicenseRef-ABPM
"""rezerwacje: reguła terminów bez nakładania w definicji obiektu

Revision ID: 0133
Revises: 0132
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0133"
down_revision = "0132"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.add_column(sa.Column("booking", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.drop_column("booking")
