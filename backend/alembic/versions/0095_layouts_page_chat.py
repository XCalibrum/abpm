# SPDX-License-Identifier: LicenseRef-ABPM
"""Nazwane układy rekordu (object_defs.layouts) i rozmowy ze strony (conversations.page_id, page_component).

Revision ID: 0095
Revises: 0094
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0095"
down_revision = "0094"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.add_column(sa.Column("layouts", sa.JSON(), nullable=True))
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("page_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("page_component", sa.String(length=40), nullable=True))
        batch.create_index("ix_conversations_page_id", ["page_id"])


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_index("ix_conversations_page_id")
        batch.drop_column("page_component")
        batch.drop_column("page_id")
    with op.batch_alter_table("object_defs") as batch:
        batch.drop_column("layouts")
