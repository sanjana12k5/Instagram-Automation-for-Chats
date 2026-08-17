"""initial migration

Revision ID: 001_initial
Revises: 
Create Date: 2026-08-17 09:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'rules',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('keyword', sa.String(), nullable=False),
        sa.Column('dm_message', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rules_keyword'), 'rules', ['keyword'], unique=False)

    op.create_table(
        'events',
        sa.Column('event_id', sa.String(), nullable=False),
        sa.Column('event_type', sa.String(), nullable=False),
        sa.Column('comment_id', sa.String(), nullable=True),
        sa.Column('processed', sa.Boolean(), nullable=False),
        sa.Column('is_duplicate', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('event_id')
    )
    op.create_index(op.f('ix_events_comment_id'), 'events', ['comment_id'], unique=False)
    op.create_index(op.f('ix_events_event_id'), 'events', ['event_id'], unique=False)
    op.create_index(op.f('ix_events_event_type'), 'events', ['event_type'], unique=False)
    op.create_index(op.f('ix_events_is_duplicate'), 'events', ['is_duplicate'], unique=False)

    op.create_table(
        'dms',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('rule_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('comment_id', sa.String(), nullable=False),
        sa.Column('dm_id', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('retry_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['rule_id'], ['rules.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('rule_id', 'user_id', name='uq_rule_user')
    )
    op.create_index(op.f('ix_dms_comment_id'), 'dms', ['comment_id'], unique=False)
    op.create_index(op.f('ix_dms_dm_id'), 'dms', ['dm_id'], unique=False)
    op.create_index(op.f('ix_dms_rule_id'), 'dms', ['rule_id'], unique=False)
    op.create_index(op.f('ix_dms_status'), 'dms', ['status'], unique=False)
    op.create_index(op.f('ix_dms_user_id'), 'dms', ['user_id'], unique=False)

    op.create_table(
        'deleted_comments',
        sa.Column('comment_id', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('comment_id')
    )
    op.create_index(op.f('ix_deleted_comments_comment_id'), 'deleted_comments', ['comment_id'], unique=False)

    op.create_table(
        'duplicate_logs',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('duplicate_type', sa.String(), nullable=False),
        sa.Column('reference_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_duplicate_logs_duplicate_type'), 'duplicate_logs', ['duplicate_type'], unique=False)
    op.create_index(op.f('ix_duplicate_logs_reference_id'), 'duplicate_logs', ['reference_id'], unique=False)


def downgrade() -> None:
    op.drop_table('duplicate_logs')
    op.drop_table('deleted_comments')
    op.drop_table('dms')
    op.drop_table('events')
    op.drop_table('rules')
