# SPDX-License-Identifier: LicenseRef-ABPM
"""process_autolayout: kroki bez pola ``row`` — układ kanwy wynika z grafu

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-23 14:00:00

Dane: usuwa ``row`` z kroków w ``processes.spec`` i ``process_versions.spec`` (definicja jest
walidowana z ``extra="forbid"``). Schemat tabel bez zmian.
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def _strip(table: str) -> None:
    conn = op.get_bind()
    for row_id, raw in conn.execute(sa.text(f"SELECT id, spec FROM {table}")).fetchall():
        spec: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
        steps = spec.get("steps") or []
        if not any("row" in s for s in steps):
            continue
        for s in steps:
            s.pop("row", None)
        conn.execute(
            sa.text(f"UPDATE {table} SET spec = :spec WHERE id = :id"),
            {"spec": json.dumps(spec), "id": row_id},
        )


def upgrade() -> None:
    _strip("processes")
    _strip("process_versions")


def downgrade() -> None:
    pass  # ``row`` miało wartość domyślną — definicje bez niego są poprawne także przed 0011
