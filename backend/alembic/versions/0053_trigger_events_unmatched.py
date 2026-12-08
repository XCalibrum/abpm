# SPDX-License-Identifier: LicenseRef-ABPM
"""zdarzenia przetworzone bez przebiegu dostają status „bez odbiorcy”

Dawniej zdarzenie, na które nie czekał żaden opublikowany proces, kończyło się jako ``done`` bez przebiegu. Teraz ma
status ``unmatched`` z powodem i da się je przetworzyć ponownie, więc stare wpisy dostają ten sam ślad.

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

REASON = (
    "Żaden opublikowany proces nie czekał na to zdarzenie (zapis sprzed dziennika z tym statusem)."
)


def upgrade() -> None:
    # JSON w PostgreSQL nie ma porównania, więc porównanie po tekście (działa też w SQLite)
    op.execute(
        sa.text(
            "UPDATE trigger_events SET status = 'unmatched', error = :reason "
            "WHERE status = 'done' AND (runs IS NULL OR CAST(runs AS TEXT) IN ('{}', 'null'))"
        ).bindparams(reason=REASON)
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE trigger_events SET status = 'done', error = NULL "
            "WHERE status = 'unmatched' AND error = :reason"
        ).bindparams(reason=REASON)
    )
