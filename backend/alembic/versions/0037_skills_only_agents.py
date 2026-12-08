# SPDX-License-Identifier: LicenseRef-ABPM
"""agent ma tylko skille: narzędzia, serwery MCP i wiedza z agentów przechodzą do skilli

Revision ID: 0037
Revises: 0036
Create Date: 2026-11-24
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

LEGACY = ("tools", "mcp_servers", "knowledge")


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _own_legacy(source: dict[str, Any]) -> dict[str, Any]:
    return {k: source[k] for k in LEGACY if source.get(k)}


def _skill_row(name: str, legacy: dict[str, Any], owner_id: str, now: datetime) -> dict[str, Any]:
    refs = legacy.get("mcp_servers") or []
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "instructions": "",
        "tools": legacy.get("tools") or [],
        "mcp_servers": [r["server_id"] for r in refs],
        # zawężenie do wybranych narzędzi serwera przechodzi na skill
        "mcp_tool_filter": {r["server_id"]: r["tools"] for r in refs if r.get("tools") is not None},
        "knowledge": legacy.get("knowledge") or [],
        "output_template": "",
        "owner_id": owner_id,
        "created_at": now,
        "updated_at": now,
    }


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
        source = overrides if parent_id else spec
        legacy = _own_legacy(source)
        gen_id = None
        if legacy:
            skill = _skill_row(unique(f"{row.name}: narzędzia"), legacy, row.owner_id, now)
            bind.execute(sa.insert(skills).values(**skill))
            gen_id = skill["id"]
            generated[agent_id] = gen_id
        skill_ids = list(spec.get("skills") or [])
        if parent_id:
            parent_skills = list(new_spec[parent_id].get("skills") or [])
            inherits_legacy = any(k not in overrides for k in LEGACY)
            base = list(overrides["skills"]) if "skills" in overrides else parent_skills
            if "skills" in overrides and inherits_legacy and parent_id in generated:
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
            sa.Column("mcp_tool_filter", sa.JSON(), server_default="{}", nullable=False)
        )
    _migrate_data(op.get_bind())


def downgrade() -> None:
    # dane agentów nie wracają do pól bezpośrednich: skille wygenerowane przez migrację zostają
    with op.batch_alter_table("library_skills", schema=None) as batch_op:
        batch_op.drop_column("mcp_tool_filter")
