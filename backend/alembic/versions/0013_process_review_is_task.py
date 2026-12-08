# SPDX-License-Identifier: LicenseRef-ABPM
"""process_review_is_task: krok „Przegląd” → zwykłe zadanie agenta-recenzenta

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-23 20:00:00

Dane w ``processes.spec`` i ``process_versions.spec``: krok ``review`` dostaje rodzaj ``task`` — jego kryteria
zostają jako dodatkowy focus, a zwrot do poprawki (``rework``) jako droga „gdy odrzucone”. Schemat bez zmian.
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def convert(spec: dict[str, Any]) -> bool:
    """Przerabia jedną definicję w miejscu; ``True``, gdy coś się zmieniło."""
    changed = False
    for step in spec.get("steps") or []:
        if step.get("kind") == "review":
            step["kind"] = "task"
            changed = True
    return changed


def _migrate(table: str) -> None:
    conn = op.get_bind()
    for row_id, raw in conn.execute(sa.text(f"SELECT id, spec FROM {table}")).fetchall():  # noqa: S608
        spec: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
        if convert(spec):
            conn.execute(
                sa.text(f"UPDATE {table} SET spec = :spec WHERE id = :id"),  # noqa: S608
                {"spec": json.dumps(spec), "id": row_id},
            )


def upgrade() -> None:
    _migrate("processes")
    _migrate("process_versions")


def downgrade() -> None:
    pass  # przeglądów nie da się odróżnić od zwykłych zadań
