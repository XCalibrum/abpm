# SPDX-License-Identifier: LicenseRef-ABPM
"""Goście wyłącznie z katalogu: koniec grup z rekordów obiektu.

Grupy z rekordów i wskazania na nie znikają, razem z gośćmi przy elementach, których nie ma w katalogu. Nikt nie
dostaje przez to nowego dostępu. Wypełnianie formularza z pól rekordu i mapowanie ``_guest.record_id`` też znikają.

Revision ID: 0149
Revises: 0148
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0149"
down_revision = "0148"
branch_labels = None
depends_on = None

_groups = sa.table("guest_groups", sa.column("id", sa.String), sa.column("kind", sa.String))
_members = sa.table("guest_group_members", sa.column("group_id", sa.String))
_grants = sa.table("guest_grants", sa.column("group_id", sa.String))
_guests = sa.table("guests", sa.column("id", sa.String), sa.column("person_id", sa.String))
_sessions = sa.table("guest_sessions", sa.column("guest_id", sa.String))
_access = sa.table(
    "guest_access",
    sa.column("kind", sa.String),
    sa.column("subject_id", sa.String),
    sa.column("config", sa.JSON),
)
_services = sa.table("trigger_services", sa.column("id", sa.String), sa.column("config", sa.JSON))


def upgrade() -> None:
    bind = op.get_bind()
    records = sa.select(_groups.c.id).where(_groups.c.kind == "records")
    bind.execute(_grants.delete().where(_grants.c.group_id.in_(records)))
    bind.execute(_members.delete().where(_members.c.group_id.in_(records)))
    bind.execute(_groups.delete().where(_groups.c.kind == "records"))

    orphans = sa.select(_guests.c.id).where(_guests.c.person_id.is_(None))
    bind.execute(_sessions.delete().where(_sessions.c.guest_id.in_(orphans)))
    bind.execute(_guests.delete().where(_guests.c.person_id.is_(None)))

    for kind, subject_id, config in bind.execute(sa.select(_access)).all():
        if kind != "system" and config and config.get("prefill"):
            bind.execute(
                _access.update()
                .where(_access.c.kind == kind, _access.c.subject_id == subject_id)
                .values(config={**config, "prefill": {}})
            )

    for service_id, config in bind.execute(sa.select(_services)).all():
        mapping = (config or {}).get("mapping") or {}
        kept = {k: v for k, v in mapping.items() if v != "_guest.record_id"}
        if len(kept) != len(mapping):
            bind.execute(
                _services.update()
                .where(_services.c.id == service_id)
                .values(config={**config, "mapping": kept})
            )

    with op.batch_alter_table("guests") as batch:
        batch.drop_column("record_id")
    with op.batch_alter_table("guest_groups") as batch:
        batch.drop_column("source")
        batch.drop_column("kind")


def downgrade() -> None:
    with op.batch_alter_table("guest_groups") as batch:
        batch.add_column(sa.Column("kind", sa.String(8), nullable=False, server_default="list"))
        batch.add_column(sa.Column("source", sa.JSON(), nullable=False, server_default="{}"))
    with op.batch_alter_table("guests") as batch:
        batch.add_column(sa.Column("record_id", sa.String(36), nullable=True))
