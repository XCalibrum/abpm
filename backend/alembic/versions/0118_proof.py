# SPDX-License-Identifier: LicenseRef-ABPM
"""Wynik z dowodem: wyrok kroku i numer ostatniego wyniku narzedzia na przepustce.

Revision ID: 0118
Revises: 0115
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0118"
down_revision = "0117"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("process_step_runs", sa.Column("proof", sa.JSON(), nullable=True))
    op.add_column("mcp_grants", sa.Column("result_no", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("mcp_grants", "result_no")
    op.drop_column("process_step_runs", "proof")
