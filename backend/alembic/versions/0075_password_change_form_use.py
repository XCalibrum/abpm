# SPDX-License-Identifier: LicenseRef-ABPM
"""Wymuszona zmiana hasła i uprawnienie ``form.use`` (Formularze).

Revision ID: 0075
Revises: 0074
"""

import sqlalchemy as sa

from alembic import op

revision = "0075"
down_revision = "0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "auth_sessions",
        sa.Column("domain", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # konta z uprawnieniami ustawionymi ręcznie miały dotąd Formularze, więc je zachowują
    op.execute(
        sa.text(
            "INSERT INTO user_permissions (user_id, permission) "
            "SELECT id, 'form.use' FROM users WHERE custom_permissions = :yes"
        ).bindparams(yes=True)
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM user_permissions WHERE permission = 'form.use'"))
    op.drop_column("auth_sessions", "domain")
    op.drop_column("users", "must_change_password")
