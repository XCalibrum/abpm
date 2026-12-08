# SPDX-License-Identifier: LicenseRef-ABPM
"""poczta loguje się Poświadczeniem, bez własnego hasła

Revision ID: 0068
Revises: 0067
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("mail_settings") as batch:
        batch.drop_column("secret")


def downgrade() -> None:
    op.add_column("mail_settings", sa.Column("secret", sa.JSON(none_as_null=True), nullable=True))
