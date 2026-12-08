# SPDX-License-Identifier: LicenseRef-ABPM
"""narzędzia wbudowane i Budowanie w ABPM przechodzą z agenta do skilla

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-01
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

LEGACY = ("builtin_tools", "builder")


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _label(legacy: dict[str, Any]) -> str:
    if legacy.get("builtin_tools") and legacy.get("builder"):
        return "narzędzia wbudowane i budowanie"
    return "narzędzia wbudowane" if legacy.get("builtin_tools") else "budowanie w ABPM"


def _migrate_data(bind: sa.engine.Connection) -> None:
    meta = sa.MetaData()
    agents = sa.Table("agents", meta, autoload_with=bind)
    versions = sa.Table("agent_versions", meta, autoload_with=bind)
    skills = sa.Table("library_skills", meta, autoload_with=bind)
    rows = {r.id: r for r in bind.execute(sa.select(agents)).fetchall()}
    taken = {r.name.lower() for r in bind.execute(sa.select(skills.c.name)).fetchall()}
    now = datetime.now(UTC)
    new_spec: dict[str, dict[str, Any]] = {}
    new_overrides: dict[str, dict[str, Any]] = {}
    generated: dict[str, str] = {}
    done: set[str] = set()

    def unique(base: str) -> str:
        name, n = base[:110], 1
        while name.lower() in taken:
            n += 1
            name = f"{base[:105]} ({n})"
        taken.add(name.lower())
        return name

    def process(agent_id: str) -> None:
        if agent_id in done:
            return
        done.add(agent_id)
        row = rows[agent_id]
        spec = dict(_json(row.spec) or {})
        overrides = dict(_json(row.overrides) or {})
        parent_id = row.parent_id if row.parent_id in rows else None
        if parent_id:
            process(parent_id)
        # child: własne są tylko nadpisane narzędzia wbudowane (zakres budowania zawsze szedł z rodzica)
        source = overrides if parent_id else spec
        legacy = {k: list(source[k]) for k in LEGACY if source.get(k)}
        gen_id = None
        if legacy:
            gen_id = str(uuid.uuid4())
            bind.execute(
                sa.insert(skills).values(
                    id=gen_id,
                    name=unique(f"{row.name}: {_label(legacy)}"),
                    instructions="",
                    tools=[],
                    mcp_servers=[],
                    mcp_tool_filter={},
                    knowledge=[],
                    builtin_tools=legacy.get("builtin_tools") or [],
                    builder=legacy.get("builder") or [],
                    output_template="",
                    owner_id=row.owner_id,
                    visibility=row.visibility,
                    tags=[],
                    created_at=now,
                    updated_at=now,
                )
            )
            generated[agent_id] = gen_id
        skill_ids = list(spec.get("skills") or [])
        if parent_id:
            parent_skills = list(new_spec[parent_id].get("skills") or [])
            base = list(overrides["skills"]) if "skills" in overrides else parent_skills
            if "skills" in overrides and parent_id in generated:
                base = [*base, generated[parent_id]]
            skill_ids = base
        if gen_id:
            skill_ids = [*skill_ids, gen_id]
        skill_ids = list(dict.fromkeys(skill_ids))
        for key in LEGACY:
            spec.pop(key, None)
            overrides.pop(key, None)
        spec["skills"] = skill_ids
        if parent_id and (gen_id or "skills" in overrides):
            overrides["skills"] = skill_ids
        new_spec[agent_id] = spec
        new_overrides[agent_id] = overrides

    for agent_id in rows:
        process(agent_id)
    for agent_id, spec in new_spec.items():
        bind.execute(
            sa.update(agents)
            .where(agents.c.id == agent_id)
            .values(spec=spec, overrides=new_overrides[agent_id])
        )
    # historia wersji: starsze migawki tracą pola, najnowsza dostaje nową konfigurację
    latest = {r.id: r.version for r in rows.values()}
    for v in bind.execute(sa.select(versions)).fetchall():
        spec = dict(_json(v.spec) or {})
        if v.agent_id in new_spec and v.version == latest.get(v.agent_id):
            spec = new_spec[v.agent_id]
        else:
            for key in LEGACY:
                spec.pop(key, None)
        bind.execute(sa.update(versions).where(versions.c.id == v.id).values(spec=spec))


def upgrade() -> None:
    with op.batch_alter_table("library_skills", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("builtin_tools", sa.JSON(), server_default="[]", nullable=False)
        )
        batch_op.add_column(sa.Column("builder", sa.JSON(), server_default="[]", nullable=False))
    _migrate_data(op.get_bind())


def downgrade() -> None:
    # dane agentów nie wracają do pól bezpośrednich: skille wygenerowane przez migrację zostają
    with op.batch_alter_table("library_skills", schema=None) as batch_op:
        batch_op.drop_column("builder")
        batch_op.drop_column("builtin_tools")
