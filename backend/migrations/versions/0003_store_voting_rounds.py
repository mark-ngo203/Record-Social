"""store voting rounds

Nominated albums, votes and winners now belong to a round instead of directly to a group. The four old tables are
dropped rather than converted: no route has ever written to them, so they hold no data.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-27 06:40:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.drop_table('group_user_album_history')
    op.drop_table('group_album_history')
    op.drop_table('album_votes')
    op.drop_table('candidate_pool')

    # The default fills in existing groups, and lets the previous app version keep creating groups.
    op.add_column('groups', sa.Column('nominating_days', sa.Integer(), server_default=sa.text('3'), nullable=False))
    op.create_check_constraint('ck_groups_nominating_days', 'groups', 'nominating_days >= 1')

    op.create_table('rounds',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('voting_starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('winning_album_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('voting_starts_at > opened_at', name='ck_rounds_voting_after_opening'),
    sa.CheckConstraint('closed_at IS NULL OR closed_at >= voting_starts_at', name='ck_rounds_closed_after_voting'),
    sa.CheckConstraint('(closed_at IS NULL) = (winning_album_id IS NULL)', name='ck_rounds_closed_has_winner'),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('id', 'group_id', name='uq_rounds_id_group_id')
    )
    op.create_index(op.f('ix_rounds_group_id'), 'rounds', ['group_id'], unique=False)
    op.create_index('uq_rounds_one_open_per_group', 'rounds', ['group_id'], unique=True, postgresql_where=sa.text('closed_at IS NULL'))
    op.create_table('candidate_pool',
    sa.Column('round_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.Column('nominated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['album_id'], ['albums.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['round_id'], ['rounds.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('round_id', 'album_id')
    )
    # Added last because rounds and candidate_pool reference each other.
    op.create_foreign_key('fk_rounds_winner_in_pool', 'rounds', 'candidate_pool', ['id', 'winning_album_id'], ['round_id', 'album_id'])
    op.create_table('candidate_nominators',
    sa.Column('round_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['round_id', 'album_id'], ['candidate_pool.round_id', 'candidate_pool.album_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['round_id', 'group_id'], ['rounds.id', 'rounds.group_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'group_id'], ['group_user.user_id', 'group_user.group_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('round_id', 'album_id', 'user_id')
    )
    op.create_table('album_votes',
    sa.Column('round_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['round_id', 'album_id'], ['candidate_pool.round_id', 'candidate_pool.album_id']),
    sa.ForeignKeyConstraint(['round_id', 'group_id'], ['rounds.id', 'rounds.group_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'group_id'], ['group_user.user_id', 'group_user.group_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('round_id', 'user_id')
    )


def downgrade() -> None:
    """Restore the old tables, empty. Rounds, nominations and votes are lost."""
    op.drop_constraint('fk_rounds_winner_in_pool', 'rounds', type_='foreignkey')
    op.drop_table('album_votes')
    op.drop_table('candidate_nominators')
    op.drop_table('candidate_pool')
    op.drop_table('rounds')
    op.drop_column('groups', 'nominating_days')

    op.create_table('candidate_pool',
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['album_id'], ['albums.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('album_id', 'group_id')
    )
    op.create_table('album_votes',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.Column('candidate_group_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['candidate_group_id', 'album_id'], ['candidate_pool.group_id', 'candidate_pool.album_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'group_id'], ['group_user.user_id', 'group_user.group_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'group_id', 'album_id', 'candidate_group_id')
    )
    op.create_table('group_album_history',
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.Column('month', sa.Integer(), nullable=False),
    sa.Column('year', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['album_id'], ['albums.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('group_id', 'album_id')
    )
    op.create_table('group_user_album_history',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('group_id', sa.Integer(), nullable=False),
    sa.Column('history_group_id', sa.Integer(), nullable=False),
    sa.Column('album_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['history_group_id', 'album_id'], ['group_album_history.group_id', 'group_album_history.album_id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id', 'group_id'], ['group_user.user_id', 'group_user.group_id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'group_id', 'history_group_id', 'album_id')
    )
