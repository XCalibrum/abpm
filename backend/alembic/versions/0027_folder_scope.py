# SPDX-License-Identifier: LicenseRef-ABPM
"""foldery per rodzaj zasobów (każdy ma własne drzewo)

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # dotychczasowe foldery należały do agentów; procesy, skille i wiedza wracają do katalogu głównego
    # (ADD COLUMN bez przebudowy tabeli — przebudowa `folders` wyzerowałaby folder_id zasobów)
    op.add_column("folders", sa.Column("scope", sa.String(length=16), nullable=False, server_default="agents"))
    op.create_index("ix_folders_scope", "folders", ["scope"], unique=False)
    for table in ("processes", "library_skills", "library_knowledge"):
        op.execute(f"UPDATE {table} SET folder_id = NULL")


def downgrade() -> None:
    with op.batch_alter_table("folders", schema=None) as batch_op:
        batch_op.drop_index("ix_folders_scope")
        batch_op.drop_column("scope")
