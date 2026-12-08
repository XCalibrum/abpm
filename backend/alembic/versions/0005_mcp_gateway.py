# SPDX-License-Identifier: LicenseRef-ABPM
"""mcp_gateway

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-22 21:47:26.862915
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('mcp_grants',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('run_id', sa.String(length=36), nullable=True),
    sa.Column('agent_id', sa.String(length=36), nullable=True),
    sa.Column('tools', sa.JSON(), nullable=False),
    sa.Column('builtins', sa.JSON(), nullable=False),
    sa.Column('created_at', app.core.db.UTCDateTime(timezone=True), nullable=False),
    sa.Column('expires_at', app.core.db.UTCDateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', app.core.db.UTCDateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_mcp_grants')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_mcp_grants_token_hash'))
    )
    with op.batch_alter_table('mcp_grants', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mcp_grants_run_id'), ['run_id'], unique=False)

    op.create_table('mcp_servers',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('transport', sa.String(length=8), nullable=False),
    sa.Column('command', sa.String(length=500), nullable=True),
    sa.Column('args', sa.JSON(), nullable=False),
    sa.Column('env_sealed', sa.JSON(), nullable=False),
    sa.Column('url', sa.String(length=2000), nullable=True),
    sa.Column('credential_id', sa.String(length=36), nullable=True),
    sa.Column('tools', sa.JSON(), nullable=False),
    sa.Column('discovered_at', app.core.db.UTCDateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_at', app.core.db.UTCDateTime(timezone=True), nullable=False),
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['credential_id'], ['credentials.id'], name=op.f('fk_mcp_servers_credential_id_credentials'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_mcp_servers_owner_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_mcp_servers')),
    sa.UniqueConstraint('name', name=op.f('uq_mcp_servers_name'))
    )
    with op.batch_alter_table('mcp_servers', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mcp_servers_credential_id'), ['credential_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_mcp_servers_owner_id'), ['owner_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('mcp_servers', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mcp_servers_owner_id'))
        batch_op.drop_index(batch_op.f('ix_mcp_servers_credential_id'))

    op.drop_table('mcp_servers')
    with op.batch_alter_table('mcp_grants', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_mcp_grants_run_id'))

    op.drop_table('mcp_grants')
