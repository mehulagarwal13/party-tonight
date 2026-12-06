import uuid
from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Entity, str_enum
from app.models.enums import BookingStatus, WaitlistStatus

# A guest may have only one of these per party at a time (enforced by a partial unique index).
ACTIVE_STATUSES = (
    BookingStatus.requested,
    BookingStatus.pending_payment,
    BookingStatus.confirmed,
    BookingStatus.checked_in,
)
_ACTIVE_SQL = "status IN ('requested', 'pending_payment', 'confirmed', 'checked_in')"
_KEPT_SQL = "status IN ('requested', 'pending_payment', 'confirmed', 'checked_in', 'completed')"


class Booking(Entity):
    """Owned by the guest-side dev. Money is integer paise; see services/pricing.quote."""

    __tablename__ = "bookings"
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"))
    tier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ticket_tiers.id"))
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    quantity: Mapped[int]
    amount_paise: Mapped[int]  # ticket total (price x quantity)
    fee_paise: Mapped[int] = mapped_column(default=0)  # platform fee the guest pays on top
    commission_bps: Mapped[int] = mapped_column(default=0)  # host commission rate at booking time
    status: Mapped[BookingStatus] = mapped_column(str_enum(BookingStatus))
    hold_expires_at: Mapped[datetime | None] = mapped_column(default=None)
    request_note: Mapped[str | None] = mapped_column(String(300), default=None)
    checked_in_at: Mapped[datetime | None] = mapped_column(default=None)
    cancelled_at: Mapped[datetime | None] = mapped_column(default=None)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)  # host approve/reject time
    # A discount is already off amount_paise, so refunds, fees and payouts need no special case.
    discount_paise: Mapped[int] = mapped_column(default=0)  # promo code + credit, off the ticket
    credit_used_paise: Mapped[int] = mapped_column(default=0)  # the part paid from the wallet
    platform_credit_paise: Mapped[int] = mapped_column(default=0)  # the part we fund, not the host
    companions: Mapped[list[str]] = mapped_column(JSON, default=list)  # names of the other seats
    ticket_version: Mapped[int] = mapped_column(default=0)  # a transfer bumps it: old QR codes die
    transferred_at: Mapped[datetime | None] = mapped_column(default=None)
    released_at: Mapped[datetime | None] = mapped_column(
        default=None
    )  # code and credit handed back
    promo_code_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo_codes.id"), default=None
    )
    # An automatic platform offer (services/offers); it is part of discount_paise and of
    # platform_credit_paise, so the host is topped up for it at payout.
    offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("offers.id"), default=None, index=True
    )
    offer_paise: Mapped[int] = mapped_column(default=0)

    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 4", name="quantity"),
        CheckConstraint("amount_paise >= 0 AND fee_paise >= 0", name="money"),
        CheckConstraint(
            "discount_paise >= 0 AND credit_used_paise >= 0 AND platform_credit_paise >= 0"
            " AND credit_used_paise <= discount_paise AND platform_credit_paise <= discount_paise",
            name="discount",
        ),
        CheckConstraint("offer_paise >= 0 AND offer_paise <= discount_paise", name="offer"),
        Index("ix_bookings_party_id_status", "party_id", "status"),
        Index("ix_bookings_guest_id_status", "guest_id", "status"),
        Index("ix_bookings_status_hold_expires_at", "status", "hold_expires_at"),
        # One use of a code per guest, enforced by the database (a race cannot get two).
        Index(
            "uq_bookings_one_promo_per_guest",
            "promo_code_id",
            "guest_id",
            unique=True,
            sqlite_where=text("promo_code_id IS NOT NULL AND " + _KEPT_SQL),
            postgresql_where=text("promo_code_id IS NOT NULL AND " + _KEPT_SQL),
        ),
        Index(
            "uq_bookings_one_active_per_guest",
            "party_id",
            "guest_id",
            unique=True,
            sqlite_where=text(_ACTIVE_SQL),
            postgresql_where=text(_ACTIVE_SQL),
        ),
    )


class Waitlist(Entity):
    __tablename__ = "waitlist"
    party_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parties.id"))
    tier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ticket_tiers.id"))
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    quantity: Mapped[int] = mapped_column(default=1)
    status: Mapped[WaitlistStatus] = mapped_column(
        str_enum(WaitlistStatus), default=WaitlistStatus.waiting
    )
    offer_expires_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        Index("ix_waitlist_tier_id_status_created_at", "tier_id", "status", "created_at"),
        # A guest is in line for a ticket type once: waiting, or already offered a seat.
        Index(
            "uq_waitlist_one_open_per_guest_tier",
            "tier_id",
            "guest_id",
            unique=True,
            sqlite_where=text("status IN ('waiting', 'offered')"),
            postgresql_where=text("status IN ('waiting', 'offered')"),
        ),
    )
