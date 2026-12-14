# SPDX-License-Identifier: LicenseRef-ABPM
"""biblioteka formularzy: szablony (formularz z danymi)

Revision ID: 0074
Revises: 0073
Create Date: 2026-12-14
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "form_templates",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("form", sa.JSON(), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("visibility", sa.String(length=8), nullable=False, server_default="private"),
        sa.Column("folder_id", sa.String(length=36), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["folder_id"], ["folders.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("owner_id", "name"),
    )
    op.create_index("ix_form_templates_owner_id", "form_templates", ["owner_id"])
    op.create_index("ix_form_templates_visibility", "form_templates", ["visibility"])
    op.create_index("ix_form_templates_folder_id", "form_templates", ["folder_id"])


def downgrade() -> None:
    op.drop_table("form_templates")
