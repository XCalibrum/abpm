# SPDX-License-Identifier: LicenseRef-ABPM
"""Widoczność folderów: domyślnie publiczne, prywatny udostępnia się osobom i grupom jak element.

Revision ID: 0108
Revises: 0107
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0108"
down_revision = "0107"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "folders",
        sa.Column("visibility", sa.String(8), nullable=False, server_default="public"),
    )


def downgrade() -> None:
    with op.batch_alter_table("folders") as batch:
        batch.drop_column("visibility")
