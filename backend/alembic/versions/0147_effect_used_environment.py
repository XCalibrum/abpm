# SPDX-License-Identifier: LicenseRef-ABPM
"""effects: środowisko, do którego wywołanie poszło

Revision ID: 0147
Revises: 0146
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0147"
down_revision = "0146"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "effects", sa.Column("used_environment", sa.String(16), nullable=False, server_default="")
    )


def downgrade() -> None:
    op.drop_column("effects", "used_environment")
