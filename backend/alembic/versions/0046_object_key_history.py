# SPDX-License-Identifier: LicenseRef-ABPM
"""dawne ApiName obiektu (zmiana klucza po utworzeniu)

Revision ID: 0046
Revises: 0045
Create Date: 2026-11-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ADD COLUMN bez przebudowy tabeli (przebudowa przy włączonych kluczach obcych kasuje wiersze zależne)
    op.add_column(
        "object_defs", sa.Column("key_history", sa.JSON(), server_default="[]", nullable=False)
    )


def downgrade() -> None:
    with op.batch_alter_table("object_defs") as batch:
        batch.drop_column("key_history")
