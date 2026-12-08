# SPDX-License-Identifier: LicenseRef-ABPM
"""procesy: szkic i publikacja (published_version, notatka do wersji), istniejące procesy są opublikowane

Revision ID: 0039
Revises: 0038
Create Date: 2026-11-24
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processes", sa.Column("published_version", sa.Integer(), nullable=True))
    op.add_column(
        "process_versions", sa.Column("note", sa.Text(), nullable=False, server_default="")
    )
    bind = op.get_bind()
    now = datetime.now(UTC)
    rows = bind.execute(sa.text("SELECT id, spec, version, owner_id FROM processes")).fetchall()
    for pid, spec, version, owner_id in rows:
        have = bind.execute(
            sa.text("SELECT 1 FROM process_versions WHERE process_id = :p AND version = :v"),
            {"p": pid, "v": version},
        ).first()
        if have is None:  # brakująca migawka aktualnej wersji
            bind.execute(
                sa.text(
                    "INSERT INTO process_versions (id, process_id, version, spec, created_at, created_by, note)"
                    " VALUES (:i, :p, :v, :s, :t, :o, '')"
                ),
                {
                    "i": str(uuid.uuid4()),
                    "p": pid,
                    "v": version,
                    "s": spec if isinstance(spec, str) else json.dumps(spec),
                    "t": now,
                    "o": owner_id,
                },
            )
        bind.execute(
            sa.text("UPDATE processes SET published_version = :v WHERE id = :p"),
            {"v": version, "p": pid},
        )


def downgrade() -> None:
    with op.batch_alter_table("process_versions") as batch_op:
        batch_op.drop_column("note")
    with op.batch_alter_table("processes") as batch_op:
        batch_op.drop_column("published_version")
