"""add study deck, card and review tables

Revision ID: b7d42e93c1a8
Revises: 7558fc57bd1a
Create Date: 2026-12-08

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'b7d42e93c1a8'
down_revision: Union[str, None] = '7558fc57bd1a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _present(table: str) -> bool:
    return table in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    # init_db() creates these at startup, so a database that has run the app
    # already has them; only fill the gap on databases that have not.
    if not _present('study_decks'):
        op.create_table(
            'study_decks',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('topic', sa.String(), nullable=False),
            sa.Column('level', sa.String(), nullable=True),
            sa.Column('created_at', sa.Date(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
            sa.PrimaryKeyConstraint('id'),
        )

    if not _present('study_cards'):
        op.create_table(
            'study_cards',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('deck_id', sa.Integer(), nullable=False),
            sa.Column('front', sa.Text(), nullable=False),
            sa.Column('back', sa.Text(), nullable=False),
            sa.Column('technique', sa.String(), nullable=False),
            sa.Column('difficulty', sa.String(), nullable=True),
            sa.Column('due_on', sa.Date(), nullable=False),
            sa.Column('interval_step', sa.Integer(), nullable=False),
            sa.Column('ease', sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(['deck_id'], ['study_decks.id'], ),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_study_cards_deck_id', 'study_cards', ['deck_id'], unique=False)
        op.create_index('ix_study_cards_due_on', 'study_cards', ['due_on'], unique=False)

    if not _present('study_reviews'):
        op.create_table(
            'study_reviews',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('card_id', sa.Integer(), nullable=False),
            sa.Column('technique', sa.String(), nullable=False),
            sa.Column('grade', sa.String(), nullable=False),
            sa.Column('session_minutes', sa.Integer(), nullable=False),
            sa.Column('interval_days', sa.Integer(), nullable=False),
            sa.Column('ease', sa.Float(), nullable=False),
            sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['card_id'], ['study_cards.id'], ),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_study_reviews_card_id', 'study_reviews', ['card_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_study_reviews_card_id', table_name='study_reviews')
    op.drop_table('study_reviews')
    op.drop_index('ix_study_cards_due_on', table_name='study_cards')
    op.drop_index('ix_study_cards_deck_id', table_name='study_cards')
    op.drop_table('study_cards')
    op.drop_table('study_decks')
