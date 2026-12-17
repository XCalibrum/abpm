# SPDX-License-Identifier: LicenseRef-ABPM
"""Kto nadał skillowi zdolności shell i cmd:<id> (library_skills.capabilities_by).

Revision ID: 0088
Revises: 0087
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0088"
down_revision = "0087"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("library_skills") as batch_op:
        batch_op.add_column(sa.Column("capabilities_by", sa.String(36), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("library_skills") as batch_op:
        batch_op.drop_column("capabilities_by")
