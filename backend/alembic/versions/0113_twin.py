# SPDX-License-Identifier: LicenseRef-ABPM
"""Blizniak procesu: swiaty prob, warstwa zmian w rekordach i znacznik swiata na przebiegach i zadaniach.

Revision ID: 0113
Revises: 0112
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0113"
down_revision = "0112"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("process_runs", "human_tasks"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("world_id", sa.String(36), nullable=True))
            batch.create_index(f"ix_{table}_world_id", ["world_id"])
    op.create_table(
        "twin_worlds",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("process_id", sa.String(36), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("clock_start", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("clock", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("refusal", sa.JSON(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("finished_at", app.core.db.UTCDateTime(), nullable=True),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_twin_worlds_owner_id", "twin_worlds", ["owner_id"])
    op.create_index("ix_twin_worlds_process_id", "twin_worlds", ["process_id"])
    op.create_index("ix_twin_worlds_status", "twin_worlds", ["status", "finished_at"])
    op.create_table(
        "twin_records",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("world_id", sa.String(36), nullable=False),
        sa.Column("object_id", sa.String(36), nullable=False),
        sa.Column("record_id", sa.String(36), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("def_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("updated_at", app.core.db.UTCDateTime(), nullable=False),
        sa.Column("created", sa.Boolean(), nullable=False),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["world_id"], ["twin_worlds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("world_id", "record_id", name="uq_twin_records_record"),
    )
    op.create_index("ix_twin_records_object", "twin_records", ["world_id", "object_id"])


def downgrade() -> None:
    op.drop_table("twin_records")
    op.drop_table("twin_worlds")
    # przebiegi i zadania z prob bez znacznika wygladalyby jak prawdziwe
    op.execute("DELETE FROM human_tasks WHERE world_id IS NOT NULL")
    op.execute(
        "DELETE FROM process_step_runs WHERE run_id IN "
        "(SELECT id FROM process_runs WHERE world_id IS NOT NULL)"
    )
    op.execute("DELETE FROM process_runs WHERE world_id IS NOT NULL")
    for table in ("human_tasks", "process_runs"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_world_id")
            batch.drop_column("world_id")
