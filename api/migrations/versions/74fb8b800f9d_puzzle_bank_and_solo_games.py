"""puzzle bank and solo games

Revision ID: 74fb8b800f9d
Revises: 1e566694e1fe
Create Date: 2026-12-26 14:40:38.060297

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '74fb8b800f9d'
down_revision: Union[str, Sequence[str], None] = '1e566694e1fe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('puzzles',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('clues', sa.String(length=81), nullable=False),
    sa.Column('solution', sa.String(length=81), nullable=False),
    sa.Column('difficulty', sa.String(length=6), nullable=False),
    sa.Column('score', sa.Integer(), nullable=False),
    sa.Column('hardest_technique', sa.String(length=32), nullable=True),
    sa.Column('pool', sa.String(length=5), nullable=False),
    sa.Column('number', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(pool = 'level') = (number IS NOT NULL)", name=op.f('ck_puzzles_levels_are_numbered')),
    sa.CheckConstraint("clues ~ '^[0-9]{81}$'", name=op.f('ck_puzzles_clues_format')),
    sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard', 'expert')", name=op.f('ck_puzzles_difficulty')),
    sa.CheckConstraint("pool IN ('level', 'room')", name=op.f('ck_puzzles_pool')),
    sa.CheckConstraint("solution ~ '^[1-9]{81}$'", name=op.f('ck_puzzles_solution_format')),
    sa.CheckConstraint('number >= 1', name=op.f('ck_puzzles_number_positive')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_puzzles')),
    sa.UniqueConstraint('clues', name=op.f('uq_puzzles_clues')),
    sa.UniqueConstraint('difficulty', 'number', name='uq_puzzles_difficulty_number')
    )
    op.create_index('ix_puzzles_pool_difficulty', 'puzzles', ['pool', 'difficulty'], unique=False)
    op.create_table('games',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('puzzle_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=9), nullable=False),
    sa.Column('show_mistakes', sa.Boolean(), nullable=False),
    sa.Column('grid', sa.String(length=81), nullable=False),
    sa.Column('notes', postgresql.ARRAY(sa.SmallInteger()), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('mistakes', sa.Integer(), nullable=False),
    sa.Column('elapsed_ms', sa.BigInteger(), nullable=False),
    sa.Column('clock_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(status = 'active') = (ended_at IS NULL)", name=op.f('ck_games_ended')),
    sa.CheckConstraint("grid ~ '^[0-9]{81}$'", name=op.f('ck_games_grid_format')),
    sa.CheckConstraint("status = 'active' OR clock_at IS NULL", name=op.f('ck_games_clock_stops')),
    sa.CheckConstraint("status IN ('active', 'finished', 'failed', 'abandoned')", name=op.f('ck_games_status')),
    sa.CheckConstraint('cardinality(notes) = 81', name=op.f('ck_games_notes_length')),
    sa.CheckConstraint('seq >= 0 AND mistakes >= 0 AND elapsed_ms >= 0', name=op.f('ck_games_counters')),
    sa.ForeignKeyConstraint(['puzzle_id'], ['puzzles.id'], name=op.f('fk_games_puzzle_id'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_games_user_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_games'))
    )
    op.create_index(op.f('ix_games_puzzle_id'), 'games', ['puzzle_id'], unique=False)
    op.create_index('ix_games_user_id_puzzle_id', 'games', ['user_id', 'puzzle_id'], unique=False)
    op.create_index('uq_games_active', 'games', ['user_id', 'puzzle_id'], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_table('game_moves',
    sa.Column('game_id', sa.Uuid(), nullable=False),
    sa.Column('move_id', sa.String(length=64), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('action', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('changes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['game_id'], ['games.id'], name=op.f('fk_game_moves_game_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('game_id', 'move_id', name=op.f('pk_game_moves')),
    sa.UniqueConstraint('game_id', 'seq', name='uq_game_moves_game_id_seq')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('game_moves')
    op.drop_index('uq_games_active', table_name='games', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('ix_games_user_id_puzzle_id', table_name='games')
    op.drop_index(op.f('ix_games_puzzle_id'), table_name='games')
    op.drop_table('games')
    op.drop_index('ix_puzzles_pool_difficulty', table_name='puzzles')
    op.drop_table('puzzles')
