# SPDX-License-Identifier: LicenseRef-ABPM
"""zakresy Budowania w XBPM: MCP, wiedza i wyzwalacze osobno

Dotychczasowe zakresy services, skills i processes obejmowały też serwery MCP, wiedzę i wyzwalacze.
Skille z tymi zakresami dostają nowe, żeby nic im nie ubyło.

Revision ID: 0070
Revises: 0069
Create Date: 2026-12-09
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0070"
down_revision = "0069"
branch_labels = None
depends_on = None

SPLIT = {"services": "mcp", "skills": "knowledge", "processes": "triggers"}


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def upgrade() -> None:
    bind = op.get_bind()
    skills = sa.Table("library_skills", sa.MetaData(), autoload_with=bind)
    for row in bind.execute(sa.select(skills.c.id, skills.c.builder)).fetchall():
        old = list(_json(row.builder) or [])
        new = list(old)
        for scope, added in SPLIT.items():
            if scope in old and added not in new:
                new.append(added)
        if new != old:
            bind.execute(sa.update(skills).where(skills.c.id == row.id).values(builder=new))


def downgrade() -> None:
    bind = op.get_bind()
    skills = sa.Table("library_skills", sa.MetaData(), autoload_with=bind)
    added = set(SPLIT.values())
    for row in bind.execute(sa.select(skills.c.id, skills.c.builder)).fetchall():
        old = list(_json(row.builder) or [])
        new = [x for x in old if x not in added]
        if new != old:
            bind.execute(sa.update(skills).where(skills.c.id == row.id).values(builder=new))
