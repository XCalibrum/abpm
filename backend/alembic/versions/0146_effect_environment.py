# SPDX-License-Identifier: LicenseRef-ABPM
"""effects: środowisko usługi przy skutku

Revision ID: 0146
Revises: 0145
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0146"
down_revision = "0145"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "effects", sa.Column("environment", sa.String(16), nullable=False, server_default="")
    )


def downgrade() -> None:
    op.drop_column("effects", "environment")
