"""money: ledger, automatic payouts, TDS

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-07 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0021'
down_revision: Union[str, Sequence[str], None] = '0020'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_PAYOUT = ("held", "paused", "released", "paid")
NEW_PAYOUT = ("held", "paused", "released", "processing", "paid", "failed")
ACCOUNTS = (
    "gateway_in", "escrow", "host_payable", "platform_revenue", "platform_promo",
    "refunds_out", "chargebacks_out", "gateway_out", "tds_withheld",
)  # fmt: skip


def _swap_check(table: str, name: str, column: str, values: Sequence[str]) -> None:
    """Alembic does not see changes to an enum's allowed values, so the CHECK is replaced by hand."""
    listed = ", ".join(f"'{v}'" for v in values)
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(op.f(name), type_="check")
        batch.create_check_constraint(op.f(name), f"{column} IN ({listed})")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('ledger_entries',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('account', sa.Enum(*ACCOUNTS, name='ledgeraccount', native_enum=False, create_constraint=True, length=32, validate_strings=True), nullable=False),
    sa.Column('amount_paise', sa.Integer(), nullable=False),
    sa.Column('source_type', sa.String(length=24), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('line', sa.String(length=24), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ledger_entries')),
    sa.UniqueConstraint('source_type', 'source_id', 'line', name='one_line_per_source')
    )
    with op.batch_alter_table('ledger_entries', schema=None) as batch_op:
        batch_op.create_index('ix_ledger_entries_account', ['account'], unique=False)

    with op.batch_alter_table('host_accounts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('payout_fund_account_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('payout_fund_account_handle', sa.String(length=100), nullable=True))

    with op.batch_alter_table('payouts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('revenue_paise', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('topup_paise', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('tds_paise', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('retry_from', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('last_error', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('gateway_ref', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('approved_by', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_payouts_approved_by_users'), 'users', ['approved_by'], ['id'])
        batch_op.create_check_constraint(
            batch_op.f('ck_payouts_money_parts'),
            'revenue_paise >= 0 AND topup_paise >= 0 AND tds_paise >= 0 AND tds_paise <= amount_paise',
        )
    _swap_check("payouts", "ck_payouts_payoutstatus", "status", NEW_PAYOUT)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE payouts SET status = 'released' WHERE status IN ('processing', 'failed')")
    _swap_check("payouts", "ck_payouts_payoutstatus", "status", OLD_PAYOUT)
    with op.batch_alter_table('payouts', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('ck_payouts_money_parts'), type_='check')
        batch_op.drop_constraint(batch_op.f('fk_payouts_approved_by_users'), type_='foreignkey')
        for column in ('approved_at', 'approved_by', 'gateway_ref', 'last_error', 'next_attempt_at',
                       'retry_from', 'attempts', 'tds_paise', 'topup_paise', 'revenue_paise'):
            batch_op.drop_column(column)

    with op.batch_alter_table('host_accounts', schema=None) as batch_op:
        batch_op.drop_column('payout_fund_account_handle')
        batch_op.drop_column('payout_fund_account_id')

    with op.batch_alter_table('ledger_entries', schema=None) as batch_op:
        batch_op.drop_index('ix_ledger_entries_account')

    op.drop_table('ledger_entries')
