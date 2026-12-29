# SPDX-License-Identifier: LicenseRef-ABPM
"""page trigger services

Link publiczny i urządzenia stron przechodzą z edytora do usług wyzwalających „Strona”. Publikacje i urządzenia
(z tokenami) zostają bez zmian, dostają tylko usługę, przez którą się je prowadzi.

Revision ID: 0137
Revises: 0136
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0137"
down_revision = "0136"
branch_labels = None
depends_on = None

_services = sa.table(
    "trigger_services",
    sa.column("id", sa.String),
    sa.column("name", sa.String),
    sa.column("kind", sa.String),
    sa.column("event_name", sa.String),
    sa.column("enabled", sa.Boolean),
    sa.column("config", sa.JSON),
    sa.column("page_id", sa.String),
    sa.column("owner_id", sa.String),
    sa.column("visibility", sa.String),
    sa.column("created_by", sa.String),
    sa.column("updated_by", sa.String),
    sa.column("created_at", UTCDateTime(timezone=True)),
    sa.column("updated_at", UTCDateTime(timezone=True)),
)


def _free_name(wanted: str, taken: set[str]) -> str:
    name, nr = wanted[:120], 1
    while name in taken:
        nr += 1
        tail = f" (strona {nr})"
        name = f"{wanted[: 120 - len(tail)]}{tail}"
    taken.add(name)
    return name


def upgrade() -> None:
    op.add_column("trigger_services", sa.Column("page_id", sa.String(36), nullable=True))
    op.create_index(
        "ix_trigger_services_page_id", "trigger_services", ["page_id"], unique=True
    )
    db = op.get_bind()
    users = {r[0] for r in db.execute(sa.text("SELECT id FROM users"))}
    taken = {r[0] for r in db.execute(sa.text("SELECT name FROM trigger_services"))}
    # kto ostatnio prowadził udostępnianie: zapis zgody, a bez niego dodający urządzenie
    who: dict[str, str] = {}
    for page_id, user_id in db.execute(
        sa.text("SELECT page_id, created_by FROM page_devices ORDER BY created_at")
    ):
        who[page_id] = user_id
    for page_id, user_id in db.execute(
        sa.text("SELECT page_id, updated_by FROM page_publications")
    ):
        who[page_id] = user_id
    now = datetime.now(UTC)
    pages = list(db.execute(sa.text("SELECT id, name, owner_id FROM pages ORDER BY name")))
    for page_id, name, owner_id in pages:
        if page_id not in who:
            continue
        owner = who[page_id] if who[page_id] in users else owner_id
        db.execute(
            _services.insert().values(
                id=str(uuid.uuid4()),
                name=_free_name(name, taken),
                kind="page",
                event_name="",
                enabled=True,
                config={},
                page_id=page_id,
                owner_id=owner,
                visibility="private",
                created_by=owner,
                updated_by=owner,
                created_at=now,
                updated_at=now,
            )
        )


def downgrade() -> None:
    op.execute("DELETE FROM trigger_services WHERE kind = 'page'")
    op.drop_index("ix_trigger_services_page_id", table_name="trigger_services")
    op.drop_column("trigger_services", "page_id")
