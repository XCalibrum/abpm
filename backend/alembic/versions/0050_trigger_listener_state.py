# SPDX-License-Identifier: LicenseRef-ABPM
"""trigger_listener_state

Revision ID: 0050
Revises: 0049
Create Date: 2026-11-30 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trigger_services") as batch:
        batch.add_column(sa.Column("listener_state", sa.String(length=12), nullable=True))
        batch.add_column(sa.Column("listener_since", app.core.db.UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("trigger_services") as batch:
        batch.drop_column("listener_since")
        batch.drop_column("listener_state")
