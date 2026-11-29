"""payout ledger: paid payouts with the bank reference, and the new enum values

Revision ID: 0002
Revises: 0001
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_PAYOUT = ("held", "paused", "released")
NEW_PAYOUT = (*OLD_PAYOUT, "paid")
OLD_KINDS = (
    "booking_confirmed", "booking_request", "request_approved", "request_rejected",
    "booking_cancelled", "party_reminder", "rating_request", "listing_approved",
    "listing_rejected", "waitlist_offer",
)  # fmt: skip
NEW_KINDS = (*OLD_KINDS, "payout_paid")


def _swap_check(table: str, name: str, column: str, values: Sequence[str]) -> None:
    """Alembic does not see changes to an enum's allowed values, so the CHECK is replaced by hand."""
    listed = ", ".join(f"'{v}'" for v in values)
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(op.f(name), type_="check")  # op.f: the name is already final
        batch.create_check_constraint(op.f(name), f"{column} IN ({listed})")


def upgrade() -> None:
    with op.batch_alter_table("payouts") as batch:
        batch.add_column(sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("payment_reference", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("paid_by", sa.Uuid(), nullable=True))
        batch.create_foreign_key(op.f("fk_payouts_paid_by_users"), "users", ["paid_by"], ["id"])
    _swap_check("payouts", "ck_payouts_payoutstatus", "status", NEW_PAYOUT)
    _swap_check("notifications", "ck_notifications_notificationkind", "kind", NEW_KINDS)


def downgrade() -> None:
    op.execute("UPDATE payouts SET status = 'released' WHERE status = 'paid'")
    op.execute("DELETE FROM notifications WHERE kind = 'payout_paid'")
    _swap_check("notifications", "ck_notifications_notificationkind", "kind", OLD_KINDS)
    _swap_check("payouts", "ck_payouts_payoutstatus", "status", OLD_PAYOUT)
    with op.batch_alter_table("payouts") as batch:
        batch.drop_constraint(op.f("fk_payouts_paid_by_users"), type_="foreignkey")
        batch.drop_column("paid_by")
        batch.drop_column("payment_reference")
        batch.drop_column("paid_at")
