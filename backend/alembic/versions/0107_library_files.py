# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka plików agentów: tabela plików z folderem, widocznością i źródłem.

Revision ID: 0107
Revises: 0106
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

import app.core.db


revision = '0107'
down_revision = '0106'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('library_files',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=300), nullable=False),
    sa.Column('media_type', sa.String(length=120), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('source', sa.String(length=8), nullable=False),
    sa.Column('run_id', sa.String(length=36), nullable=True),
    sa.Column('source_ref', sa.String(length=36), nullable=True),
    sa.Column('agent_id', sa.String(length=36), nullable=True),
    sa.Column('agent_name', sa.String(length=120), nullable=False),
    sa.Column('origin_path', sa.String(length=2000), nullable=False),
    sa.Column('created_at', app.core.db.UTCDateTime(timezone=True), nullable=False),
    sa.Column('created_by', sa.String(length=36), nullable=True),
    sa.Column('updated_by', sa.String(length=36), nullable=True),
    sa.Column('updated_at', app.core.db.UTCDateTime(timezone=True), nullable=False),
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.Column('visibility', sa.String(length=8), server_default='private', nullable=False),
    sa.Column('folder_id', sa.String(length=36), nullable=True),
    sa.ForeignKeyConstraint(['folder_id'], ['folders.id'], name=op.f('fk_library_files_folder_id_folders'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_library_files_owner_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_library_files'))
    )
    with op.batch_alter_table('library_files', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_library_files_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_library_files_folder_id'), ['folder_id'], unique=False)
        batch_op.create_index('ix_library_files_owner_created', ['owner_id', 'created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_library_files_owner_id'), ['owner_id'], unique=False)
        batch_op.create_index('ix_library_files_run', ['run_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_library_files_source'), ['source'], unique=False)
        batch_op.create_index(batch_op.f('ix_library_files_visibility'), ['visibility'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('library_files', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_library_files_visibility'))
        batch_op.drop_index(batch_op.f('ix_library_files_source'))
        batch_op.drop_index('ix_library_files_run')
        batch_op.drop_index(batch_op.f('ix_library_files_owner_id'))
        batch_op.drop_index('ix_library_files_owner_created')
        batch_op.drop_index(batch_op.f('ix_library_files_folder_id'))
        batch_op.drop_index(batch_op.f('ix_library_files_created_at'))

    op.drop_table('library_files')
