# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczekalnia skutkow: czas wyslania, zaszyfrowane dane, dzierzawa wezla i decyzja czlowieka.

Revision ID: 0117
Revises: 0115
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0117"
down_revision = "0116"
branch_labels = None
depends_on = None

NULLABLE = ("step_run_id", "send_at", "payload", "result", "owner_node", "lease_until")


def upgrade() -> None:
    with op.batch_alter_table("effects") as t:
        t.add_column(sa.Column("kind", sa.String(12), nullable=False, server_default="service"))
        t.add_column(sa.Column("held", sa.Boolean(), nullable=False, server_default=sa.false()))
        t.add_column(sa.Column("scope", sa.String(64), nullable=False, server_default=""))
        t.add_column(sa.Column("step_run_id", sa.String(36), nullable=True))
        t.add_column(sa.Column("send_at", app.core.db.UTCDateTime(), nullable=True))
        t.add_column(sa.Column("payload", sa.JSON(none_as_null=True), nullable=True))
        t.add_column(sa.Column("result", sa.JSON(none_as_null=True), nullable=True))
        t.add_column(sa.Column("owner_node", sa.String(40), nullable=True))
        t.add_column(sa.Column("lease_until", app.core.db.UTCDateTime(), nullable=True))
        t.add_column(sa.Column("decided_by", sa.String(36), nullable=True))
        t.add_column(sa.Column("decided_at", app.core.db.UTCDateTime(), nullable=True))
        t.create_index("ix_effects_outcome", ["outcome", "send_at"])


def downgrade() -> None:
    with op.batch_alter_table("effects") as t:
        t.drop_index("ix_effects_outcome")
        for name in (*NULLABLE, "decided_by", "decided_at", "kind", "held", "scope"):
            t.drop_column(name)
