# SPDX-License-Identifier: LicenseRef-ABPM
"""Podgląd osobno od zmian: nowe uprawnienia nadane kontom z ręcznym zestawem tak, by nic im nie ubyło.

Revision ID: 0103
Revises: 0102
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0103"
down_revision = "0102"
branch_labels = None
depends_on = None

#: dawne uprawnienie -> nowe, które wcześniej było jego częścią
_GRANTS = {
    "object.manage": ["record.manage"],
    "service.manage": ["trigger.manage"],
    "settings.manage": ["usage.view"],
}
#: Współdzielenie widział każdy, kto zarządzał którymś z tych zasobów
_SHARING = (
    "object.manage",
    "skill.manage",
    "agent.manage",
    "process.manage",
    "service.manage",
    "mcp.manage",
)


def _grant(old: tuple[str, ...], new: str) -> None:
    stmt = sa.text(
        "INSERT INTO user_permissions (user_id, permission) "
        "SELECT DISTINCT user_id, :new FROM user_permissions WHERE permission IN :old "
        "AND user_id NOT IN (SELECT user_id FROM user_permissions WHERE permission = :new)"
    ).bindparams(sa.bindparam("old", expanding=True))
    op.execute(stmt.bindparams(new=new, old=list(old)))


def upgrade() -> None:
    for old, news in _GRANTS.items():
        for new in news:
            _grant((old,), new)
    _grant(_SHARING, "sharing.manage")


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM user_permissions WHERE permission IN "
            "('record.manage', 'trigger.manage', 'usage.view', 'sharing.manage')"
        )
    )
