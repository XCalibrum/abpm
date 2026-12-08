# SPDX-License-Identifier: LicenseRef-ABPM
"""library: skille i wiedza definiowane raz, agent wybiera je po identyfikatorze

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-23 12:00:00

Dane: skille i źródła wiedzy zapisane dotąd w konfiguracji agentów (``agents.spec`` i migawki
``agent_versions.spec``) trafiają do biblioteki; konfiguracja dostaje ich identyfikatory.
Identyczne skille (ta sama treść) i źródła są łączone; kolizja nazw skilli → przyrostek „(2)”.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _create_tables() -> None:
    op.create_table(
        "library_skills",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("tools", sa.JSON(), nullable=False),
        sa.Column("output_template", sa.Text(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_library_skills_owner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_library_skills_owner_id"), "library_skills", ["owner_id"])
    op.create_table(
        "library_knowledge",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("created_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_library_knowledge_owner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_library_knowledge_owner_id"), "library_knowledge", ["owner_id"])


SKILLS = sa.table(
    "library_skills",
    sa.column("id", sa.String),
    sa.column("name", sa.String),
    sa.column("instructions", sa.Text),
    sa.column("tools", sa.JSON),
    sa.column("output_template", sa.Text),
    sa.column("created_at", app.core.db.UTCDateTime()),
    sa.column("updated_at", app.core.db.UTCDateTime()),
    sa.column("owner_id", sa.String),
)
KNOWLEDGE = sa.table(
    "library_knowledge",
    sa.column("id", sa.String),
    sa.column("kind", sa.String),
    sa.column("title", sa.String),
    sa.column("value", sa.Text),
    sa.column("created_at", app.core.db.UTCDateTime()),
    sa.column("updated_at", app.core.db.UTCDateTime()),
    sa.column("owner_id", sa.String),
)


def _load(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else json.loads(value)


class _Library:
    """Zbiera skille/źródła z konfiguracji, łączy identyczne, nadaje identyfikatory."""

    def __init__(self) -> None:
        self.skills: dict[str, dict[str, Any]] = {}  # klucz treści → wiersz
        self.knowledge: dict[str, dict[str, Any]] = {}
        self.names: set[str] = set()

    def skill(self, raw: dict[str, Any], owner: str) -> str:
        body = {
            "name": str(raw.get("name") or "Skill")[:120],
            "instructions": raw.get("instructions") or "",
            "tools": raw.get("tools") or [],
            "output_template": raw.get("output_template") or "",
        }
        key = json.dumps(body, sort_keys=True)
        if key not in self.skills:
            name, n = body["name"], 2
            while name.lower() in self.names:
                name, n = f"{body['name'][:110]} ({n})", n + 1
            self.names.add(name.lower())
            self.skills[key] = {**body, "name": name, "id": str(uuid.uuid4()), "owner_id": owner}
        return str(self.skills[key]["id"])

    def source(self, raw: dict[str, Any], owner: str) -> str:
        value = str(raw.get("value") or "")
        title = str(raw.get("title") or value.split("\n")[0] or raw.get("kind") or "Źródło")[:200]
        body = {"kind": raw.get("kind") or "text", "title": title, "value": value}
        key = json.dumps(body, sort_keys=True)
        if key not in self.knowledge:
            self.knowledge[key] = {**body, "id": str(uuid.uuid4()), "owner_id": owner}
        return str(self.knowledge[key]["id"])

    def convert(self, spec: dict[str, Any], owner: str) -> dict[str, Any] | None:
        skills, knowledge = spec.get("skills") or [], spec.get("knowledge") or []
        if all(isinstance(x, str) for x in [*skills, *knowledge]):
            return None  # już w nowym formacie
        return {
            **spec,
            "skills": [x if isinstance(x, str) else self.skill(x, owner) for x in skills],
            "knowledge": [x if isinstance(x, str) else self.source(x, owner) for x in knowledge],
        }


def upgrade() -> None:
    _create_tables()
    bind = op.get_bind()
    lib = _Library()
    agents = bind.execute(sa.text("SELECT id, spec, owner_id FROM agents")).fetchall()
    owners = {a.id: a.owner_id for a in agents}
    for a in agents:
        if (spec := lib.convert(_load(a.spec), a.owner_id)) is not None:
            bind.execute(
                sa.text("UPDATE agents SET spec = :spec WHERE id = :id"),
                {"spec": json.dumps(spec), "id": a.id},
            )
    versions = bind.execute(sa.text("SELECT id, agent_id, spec FROM agent_versions")).fetchall()
    for v in versions:
        owner = owners.get(v.agent_id, "system")
        if (spec := lib.convert(_load(v.spec), owner)) is not None:
            bind.execute(
                sa.text("UPDATE agent_versions SET spec = :spec WHERE id = :id"),
                {"spec": json.dumps(spec), "id": v.id},
            )
    now = datetime.now(UTC)
    if lib.skills:
        op.bulk_insert(
            SKILLS, [{**r, "created_at": now, "updated_at": now} for r in lib.skills.values()]
        )
    if lib.knowledge:
        op.bulk_insert(
            KNOWLEDGE, [{**r, "created_at": now, "updated_at": now} for r in lib.knowledge.values()]
        )


def downgrade() -> None:
    # konfiguracje agentów zostają z identyfikatorami — powrót do starego formatu nie jest wspierany
    op.drop_table("library_knowledge")
    op.drop_table("library_skills")
