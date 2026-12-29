# SPDX-License-Identifier: LicenseRef-ABPM
"""pages: publication for guests with a one time code

Revision ID: 0142
Revises: 0141
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0142"
down_revision = "0141"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "page_publications",
        sa.Column("guest_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    with op.batch_alter_table("page_publications") as batch:
        batch.drop_column("guest_required")
