# SPDX-License-Identifier: LicenseRef-ABPM
"""guests: shared catalog of guests and groups, access grants

Gości wpisanych przy usługach przenosi do katalogu, a źródło z rekordów do grupy. Ustawienia ważności kodu były przy
usłudze, teraz są wspólne i wracają do domyślnych.

Revision ID: 0144
Revises: 0142
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

from app.core.db import UTCDateTime

revision = "0144"
down_revision = "0142"
branch_labels = None
depends_on = None

SOURCE_KEYS = ("object_id", "email_field", "name_field", "language_field", "filters")


def upgrade() -> None:
    op.create_table(
        "guest_people",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("language", sa.String(12), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=True),
        sa.UniqueConstraint("email", name="uq_guest_people_email"),
    )
    op.create_table(
        "guest_groups",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("source", sa.JSON(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=True),
        sa.UniqueConstraint("name", name="uq_guest_groups_name"),
    )
    op.create_table(
        "guest_group_members",
        sa.Column(
            "group_id",
            sa.String(36),
            sa.ForeignKey("guest_groups.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "person_id",
            sa.String(36),
            sa.ForeignKey("guest_people.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_guest_group_members_person_id", "guest_group_members", ["person_id"])
    op.create_table(
        "guest_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject_id", sa.String(36), nullable=False),
        sa.Column("person_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.UniqueConstraint("kind", "subject_id", "person_id", "group_id", name="uq_guest_grants"),
    )
    op.create_index("ix_guest_grants_person_id", "guest_grants", ["person_id"])
    op.create_index("ix_guest_grants_group_id", "guest_grants", ["group_id"])
    op.add_column("guests", sa.Column("person_id", sa.String(36), nullable=True))
    op.create_index("ix_guests_person_id", "guests", ["person_id"])
    _move()


def _move() -> None:
    db = op.get_bind()
    now = datetime.now(UTC)
    people = sa.table(
        "guest_people",
        *(sa.column(c) for c in ("id", "email", "name", "language", "active")),
        sa.column("created_at", UTCDateTime()),
    )
    groups = sa.table(
        "guest_groups",
        *(sa.column(c) for c in ("id", "name", "description", "kind")),
        sa.column("source", sa.JSON()),
        sa.column("created_at", UTCDateTime()),
    )
    grants = sa.table(
        "guest_grants",
        *(sa.column(c) for c in ("id", "kind", "subject_id", "person_id", "group_id")),
    )
    access = sa.table(
        "guest_access", sa.column("kind"), sa.column("subject_id"), sa.column("config", sa.JSON())
    )

    def grant(kind: str, subject_id: str, person_id: str = "", group_id: str = "") -> None:
        db.execute(
            grants.insert().values(
                id=str(uuid.uuid4()),
                kind=kind,
                subject_id=subject_id,
                person_id=person_id,
                group_id=group_id,
            )
        )

    known: dict[str, str] = {}
    rows = db.execute(
        sa.text(
            "SELECT id, kind, subject_id, email, name, language FROM guests "
            "WHERE record_id IS NULL ORDER BY created_at"
        )
    ).fetchall()
    for guest_id, kind, subject_id, email, name, language in rows:
        person_id = known.get(email)
        if person_id is None:
            person_id = known[email] = str(uuid.uuid4())
            db.execute(
                people.insert().values(
                    id=person_id,
                    email=email,
                    name=name,
                    language=language,
                    active=True,
                    created_at=now,
                )
            )
        db.execute(
            sa.text("UPDATE guests SET person_id = :p WHERE id = :g"),
            {"p": person_id, "g": guest_id},
        )
        grant(kind, subject_id, person_id=person_id)

    taken: set[str] = set()
    found = db.execute(sa.select(access.c.kind, access.c.subject_id, access.c.config)).fetchall()
    for kind, subject_id, raw in found:
        config: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        if config.get("object_id"):
            title = db.execute(
                sa.text("SELECT name FROM trigger_services WHERE id = :i"), {"i": subject_id}
            ).scalar()
            base = f"{str(title or subject_id)[:180]} (rekordy)"
            name, n = base, 1
            while name in taken:
                n += 1
                name = f"{base} {n}"
            taken.add(name)
            group_id = str(uuid.uuid4())
            db.execute(
                groups.insert().values(
                    id=group_id,
                    name=name,
                    description="",
                    kind="records",
                    source={k: config[k] for k in SOURCE_KEYS if k in config},
                    created_at=now,
                )
            )
            grant(kind, subject_id, group_id=group_id)
        db.execute(
            access.update()
            .where(access.c.kind == kind, access.c.subject_id == subject_id)
            .values(config={"prefill": config.get("prefill") or {}})
        )


def downgrade() -> None:
    op.drop_index("ix_guests_person_id", "guests")
    with op.batch_alter_table("guests") as batch:
        batch.drop_column("person_id")
    for table in ("guest_grants", "guest_group_members", "guest_groups", "guest_people"):
        op.drop_table(table)
