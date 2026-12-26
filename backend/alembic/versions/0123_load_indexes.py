# SPDX-License-Identifier: LicenseRef-ABPM
"""Indeksy pod duze dane: lista przebiegow, cykl silnika, kolejka agentow i dziennik zdarzen.

Revision ID: 0123
Revises: 0119
"""

from __future__ import annotations

from alembic import op

revision = "0123"
down_revision = "0119"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_process_runs_list", "process_runs", ["parent_run_id", "world_id", "created_at"]),
    ("ix_process_runs_wake", "process_runs", ["status", "wake_at"]),
    ("ix_agent_runs_finished", "agent_runs", ["finished_at"]),
    ("ix_agent_runs_list", "agent_runs", ["parent_run_id", "created_at"]),
    ("ix_trigger_events_received", "trigger_events", ["service_id", "received_at"]),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in INDEXES:
        op.drop_index(name, table_name=table)
