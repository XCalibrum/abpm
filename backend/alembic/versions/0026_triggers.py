# SPDX-License-Identifier: LicenseRef-ABPM
"""usługi wyzwalające, dziennik zdarzeń i stan harmonogramów

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trigger_services",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("event_name", sa.String(length=120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_trigger_services_owner_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trigger_services")),
        sa.UniqueConstraint("name", name=op.f("uq_trigger_services_name")),
    )
    with op.batch_alter_table("trigger_services", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_trigger_services_owner_id"), ["owner_id"], unique=False)
    op.create_table(
        "trigger_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("service_id", sa.String(length=36), nullable=False),
        sa.Column("event_name", sa.String(length=120), nullable=False),
        sa.Column("dedupe_key", sa.String(length=200), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("runs", sa.JSON(), nullable=False),
        sa.Column("received_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("processed_at", app.core.db.UTCDateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["service_id"], ["trigger_services.id"], name=op.f("fk_trigger_events_service_id_trigger_services"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trigger_events")),
        sa.UniqueConstraint("service_id", "dedupe_key", name=op.f("uq_trigger_events_service_id")),
    )
    with op.batch_alter_table("trigger_events", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_trigger_events_service_id"), ["service_id"], unique=False)
        batch_op.create_index("ix_trigger_events_status", ["status", "received_at"], unique=False)
    op.create_table(
        "schedule_state",
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("schedule", sa.String(length=120), nullable=False),
        sa.Column("next_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("last_at", app.core.db.UTCDateTime(timezone=True), nullable=True),
        sa.Column("last_run_id", sa.String(length=36), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("process_id", name=op.f("pk_schedule_state")),
    )


def downgrade() -> None:
    op.drop_table("schedule_state")
    with op.batch_alter_table("trigger_events", schema=None) as batch_op:
        batch_op.drop_index("ix_trigger_events_status")
        batch_op.drop_index(batch_op.f("ix_trigger_events_service_id"))
    op.drop_table("trigger_events")
    with op.batch_alter_table("trigger_services", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_trigger_services_owner_id"))
    op.drop_table("trigger_services")
