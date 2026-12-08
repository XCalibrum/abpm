# SPDX-License-Identifier: LicenseRef-ABPM
"""knowledge credentials

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("library_knowledge") as batch_op:
        batch_op.add_column(sa.Column("credential_id", sa.String(length=36), nullable=True))
        batch_op.create_index("ix_library_knowledge_credential_id", ["credential_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_library_knowledge_credential_id_credentials",
            "credentials",
            ["credential_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("library_knowledge") as batch_op:
        batch_op.drop_constraint(
            "fk_library_knowledge_credential_id_credentials", type_="foreignkey"
        )
        batch_op.drop_index("ix_library_knowledge_credential_id")
        batch_op.drop_column("credential_id")
