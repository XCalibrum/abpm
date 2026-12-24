# SPDX-License-Identifier: LicenseRef-ABPM
"""Role jako encje: tabela ról i dłuższy klucz roli.

Revision ID: 0106
Revises: 0105
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0106"
down_revision = "0105"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("key", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=True),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
    )
    with op.batch_alter_table("user_roles") as batch:
        batch.alter_column("role", type_=sa.String(36), existing_type=sa.String(24))
    with op.batch_alter_table("identity_providers") as batch:
        batch.alter_column("default_role", type_=sa.String(36), existing_type=sa.String(24))


def downgrade() -> None:
    with op.batch_alter_table("identity_providers") as batch:
        batch.alter_column("default_role", type_=sa.String(24), existing_type=sa.String(36))
    with op.batch_alter_table("user_roles") as batch:
        batch.alter_column("role", type_=sa.String(24), existing_type=sa.String(36))
    op.drop_table("roles")
