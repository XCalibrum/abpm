# SPDX-License-Identifier: LicenseRef-ABPM
"""Usuniecie funkcji "Wynik z dowodem": wyrok kroku i numer wyniku narzedzia.

Revision ID: 0119
Revises: 0118
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0119"
down_revision = "0118"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("process_step_runs") as batch:
        batch.drop_column("proof")
    with op.batch_alter_table("mcp_grants") as batch:
        batch.drop_column("result_no")


def downgrade() -> None:
    op.add_column("process_step_runs", sa.Column("proof", sa.JSON(), nullable=True))
    op.add_column("mcp_grants", sa.Column("result_no", sa.Integer(), nullable=True))
