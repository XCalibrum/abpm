# SPDX-License-Identifier: LicenseRef-ABPM
"""Wektory powiązań wiedzy (wyszukiwanie po znaczeniu).

Revision ID: 0130
Revises: 0129
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0130"
down_revision = "0129"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_relations", sa.Column("vector", sa.LargeBinary(), nullable=True))
    op.add_column(
        "knowledge_relations",
        sa.Column("model", sa.String(200), server_default="", nullable=False),
    )


def downgrade() -> None:
    with op.batch_alter_table("knowledge_relations") as batch:
        batch.drop_column("model")
        batch.drop_column("vector")
