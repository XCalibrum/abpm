# SPDX-License-Identifier: LicenseRef-ABPM
"""Sposób dostarczenia zdarzenia wyzwalacza (trigger_events.method).

Revision ID: 0077
Revises: 0076
"""

import sqlalchemy as sa
from alembic import op

revision = "0077"
down_revision = "0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trigger_events") as batch:
        batch.add_column(sa.Column("method", sa.String(length=16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("trigger_events") as batch:
        batch.drop_column("method")
