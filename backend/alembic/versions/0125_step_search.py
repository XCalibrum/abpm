# SPDX-License-Identifier: LicenseRef-ABPM
"""Indeks trójek znaków do szukania w tytułach i wynikach kroków (FTS5 w SQLite, pg_trgm w PostgreSQL).

Na dużej bazie obejmuje od razu wszystkie kroki, więc trwa (200 tys. kroków: kilkanaście sekund).

Revision ID: 0125
Revises: 0122
"""

from __future__ import annotations

from alembic import op

from modules.engine import search

revision = "0125"
down_revision = "0122"
branch_labels = None
depends_on = None


def upgrade() -> None:
    search.install(op.get_bind())


def downgrade() -> None:
    search.remove(op.get_bind())
