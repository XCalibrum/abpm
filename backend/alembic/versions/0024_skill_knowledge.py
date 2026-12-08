# SPDX-License-Identifier: LicenseRef-ABPM
"""skille: źródła wiedzy wymagane przez skill

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # istniejące skille dostają pustą listę wiedzy (ADD COLUMN z wartością domyślną — działa w SQLite i PostgreSQL)
    op.add_column(
        "library_skills", sa.Column("knowledge", sa.JSON(), nullable=False, server_default="[]")
    )


def downgrade() -> None:
    with op.batch_alter_table("library_skills", schema=None) as batch_op:
        batch_op.drop_column("knowledge")
