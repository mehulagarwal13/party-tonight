"""points ledger, points accounts, wallet credit from points

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-06 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PREVIOUS_REASONS = ("referral_reward", "spent", "restored", "admin_grant")
NEW_REASONS = ("points_redeemed",)


def _swap_check(table: str, name: str, column: str, values) -> None:  # type: ignore[no-untyped-def]
    """Alembic does not see changes to an enum's allowed values, so the CHECK is replaced by hand."""
    listed = ", ".join(f"'{v}'" for v in values)
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(op.f(name), type_="check")
        batch.create_check_constraint(op.f(name), f"{column} IN ({listed})")


def upgrade() -> None:
    """Upgrade schema."""
    _swap_check("credit_entries", "ck_credit_entries_creditreason", "reason", (*PREVIOUS_REASONS, *NEW_REASONS))
    op.create_table('point_entries',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('points', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Enum('attended', 'first_attended', 'host_party', 'host_guests', 'referral_referrer', 'referral_friend', 'review', 'streak', 'quest', 'admin_adjust', 'revoked', 'redeemed', name='pointreason', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('ref_id', sa.Uuid(), nullable=False),
    sa.Column('earned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('note', sa.String(length=120), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('points != 0', name=op.f('ck_point_entries_points')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_point_entries_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_point_entries')),
    sa.UniqueConstraint('user_id', 'reason', 'ref_id', name='once_per_fact')
    )
    with op.batch_alter_table('point_entries', schema=None) as batch_op:
        batch_op.create_index('ix_point_entries_earned_at_user_id', ['earned_at', 'user_id'], unique=False)

    op.create_table('points_accounts',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('balance', sa.Integer(), nullable=False),
    sa.Column('lifetime', sa.Integer(), nullable=False),
    sa.Column('hidden', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('balance >= 0 AND lifetime >= 0', name=op.f('ck_points_accounts_balance')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_points_accounts_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_points_accounts'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('points_accounts')
    with op.batch_alter_table('point_entries', schema=None) as batch_op:
        batch_op.drop_index('ix_point_entries_earned_at_user_id')

    op.drop_table('point_entries')
    op.execute("DELETE FROM credit_entries WHERE reason = 'points_redeemed'")
    _swap_check("credit_entries", "ck_credit_entries_creditreason", "reason", PREVIOUS_REASONS)
