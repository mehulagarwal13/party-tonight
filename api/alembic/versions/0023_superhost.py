"""superhost

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-07 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PREVIOUS_KINDS = (
    "booking_confirmed", "booking_request", "request_approved", "request_rejected",
    "booking_cancelled", "party_reminder", "rating_request", "listing_approved",
    "listing_rejected", "waitlist_offer", "payout_paid", "new_message", "saved_filling",
    "credit_earned", "new_announcement", "followed_host_party", "ticket_transferred",
    "support_reply", "co_host_invited", "season_prize",
)  # fmt: skip


def _swap_check(values) -> None:  # type: ignore[no-untyped-def]
    """Alembic does not see a new enum value, so the CHECK on notifications.kind is replaced."""
    listed = ", ".join(f"'{v}'" for v in values)
    with op.batch_alter_table("notifications") as batch:
        batch.drop_constraint(op.f("ck_notifications_notificationkind"), type_="check")
        batch.create_check_constraint(op.f("ck_notifications_notificationkind"), f"kind IN ({listed})")


def upgrade() -> None:
    """Upgrade schema."""
    _swap_check((*PREVIOUS_KINDS, "superhost_earned", "superhost_lost"))
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('superhost_since', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM notifications WHERE kind IN ('superhost_earned', 'superhost_lost')")
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_column('superhost_since')
    _swap_check(PREVIOUS_KINDS)
