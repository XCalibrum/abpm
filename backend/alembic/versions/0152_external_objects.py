# SPDX-License-Identifier: LicenseRef-ABPM
"""Obiekty zewnętrzne: źródło rekordów i dłuższe id rekordu w historii przebiegu.

Revision ID: 0152
Revises: 0151
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0152"
down_revision = "0151"
branch_labels = None
depends_on = None


def _resize(size: int, before: int) -> None:
    # do tej tabeli nic się nie odwołuje, więc przebudowa w SQLite niczego nie kasuje kaskadą
    with op.batch_alter_table("process_run_records") as batch:
        batch.alter_column(
            "record_id",
            existing_type=sa.String(before),
            type_=sa.String(size),
            existing_nullable=False,
        )


def upgrade() -> None:
    op.add_column("object_defs", sa.Column("external", sa.JSON(), nullable=True))
    _resize(200, 36)


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM process_run_records WHERE length(record_id) > 36"))
    _resize(36, 200)
    op.drop_column("object_defs", "external")
