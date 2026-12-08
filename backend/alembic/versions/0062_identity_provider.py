# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie domenowe: konfiguracja IdP i pola konta domenowego (JIT)."""

import sqlalchemy as sa

from alembic import op

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("auth_source", sa.String(8), server_default="local", nullable=False))
    op.add_column("users", sa.Column("auth_domain", sa.String(120), nullable=True))
    op.add_column("users", sa.Column("external_id", sa.String(255), nullable=True))
    op.create_index("ix_users_external_id", "users", ["external_id"], unique=True)
    op.create_table(
        "identity_providers",
        sa.Column("id", sa.String(16), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("domain", sa.String(120), nullable=False),
        sa.Column("default_role", sa.String(24), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("secret", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("identity_providers")
    op.drop_index("ix_users_external_id", table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("external_id")
        batch.drop_column("auth_domain")
        batch.drop_column("auth_source")
