"""Everything we hold about one person, as a file they can keep (their right of access).

It contains the person's OWN data only. Other people appear only as the username of someone they
chose to follow or block, never with their details; messages from the other side of a conversation
are left out; ID photos and the ID number are not here because they are deleted or never stored.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.block import Block
from app.models.booking import Booking
from app.models.follow import Follow
from app.models.host_account import HostAccount
from app.models.memory import PartyMemory
from app.models.message import Conversation, Message
from app.models.notification import Notification
from app.models.party import Party, TicketTier
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.promo import CreditEntry
from app.models.refund import Refund
from app.models.review import Report, Review
from app.models.saved import SavedParty
from app.models.support import SupportMessage, SupportTicket
from app.models.user import User

LIMIT = 2000


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def export(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    user = await session.get(User, user_id)
    profile = await session.get(Profile, user_id)
    assert user is not None and profile is not None

    async def rows(q: Any) -> list[Any]:
        return list((await session.execute(q.limit(LIMIT))).all())

    bookings = await rows(
        select(Booking, Party.title, TicketTier.name)
        .join(Party, Party.id == Booking.party_id)
        .join(TicketTier, TicketTier.id == Booking.tier_id)
        .where(Booking.guest_id == user_id)
        .order_by(Booking.created_at)
    )
    booking_ids = [b.id for b, _, _ in bookings]
    payments = await rows(select(Payment).where(Payment.booking_id.in_(booking_ids)))
    refunds = await rows(select(Refund).where(Refund.booking_id.in_(booking_ids)))
    hosted = await rows(select(Party).where(Party.host_id == user_id).order_by(Party.created_at))
    payouts = await rows(select(Payout).where(Payout.host_id == user_id))
    account = await session.get(HostAccount, user_id)
    sent = await rows(
        select(Message, Party.title)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .join(Party, Party.id == Conversation.party_id)
        .where(Message.sender_id == user_id)
        .order_by(Message.created_at)
    )
    tickets = await rows(
        select(SupportTicket)
        .where(SupportTicket.user_id == user_id)
        .order_by(SupportTicket.created_at)
    )
    support_msgs = await rows(
        select(SupportMessage, SupportTicket.subject)
        .join(SupportTicket, SupportTicket.id == SupportMessage.ticket_id)
        .where(SupportTicket.user_id == user_id)
        .order_by(SupportMessage.created_at)
    )
    reviews = await rows(select(Review).where(Review.author_id == user_id))
    reports = await rows(select(Report).where(Report.reporter_id == user_id))
    saved = await rows(
        select(Party.title)
        .join(SavedParty, SavedParty.party_id == Party.id)
        .where(SavedParty.user_id == user_id)
    )
    following = await rows(
        select(Profile.username)
        .join(Follow, Follow.host_id == Profile.user_id)
        .where(Follow.follower_id == user_id)
    )
    blocked = await rows(
        select(Profile.username)
        .join(Block, Block.blocked_id == Profile.user_id)
        .where(Block.blocker_id == user_id)
    )
    notes = await rows(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at)
    )
    credit = await rows(
        select(CreditEntry).where(CreditEntry.user_id == user_id).order_by(CreditEntry.created_at)
    )
    memories = await rows(
        select(PartyMemory, Party.title)
        .join(Party, Party.id == PartyMemory.party_id)
        .where(PartyMemory.author_id == user_id)
    )

    return {
        "exported_at": _iso(clock.utcnow()),
        "about_this_file": (
            "Everything Project Party holds about you. It lists your own data only: other people "
            "appear only as the usernames you chose to follow or block."
        ),
        "account": {
            "email": user.email, "email_confirmed_at": _iso(user.email_verified_at),
            "phone": user.phone, "phone_confirmed_at": _iso(user.phone_verified_at),
            "accepted_terms_at": _iso(user.terms_accepted_at),
            "email_notifications": user.email_notifications, "created_at": _iso(user.created_at),
        },  # fmt: skip
        "profile": {
            "username": profile.username, "full_name": profile.full_name,
            "date_of_birth": profile.dob.isoformat(), "gender": profile.gender, "bio": profile.bio,
            "interests": profile.interests, "city": profile.city, "is_host": profile.is_host,
            "identity_status": profile.verification_status.value,
            "credit_balance_paise": profile.credit_paise, "referral_code": profile.referral_code,
        },  # fmt: skip
        "bookings": [
            {
                "party": title, "ticket": tier, "seats": b.quantity, "status": b.status.value,
                "ticket_paise": b.amount_paise, "fee_paise": b.fee_paise,
                "discount_paise": b.discount_paise, "other_guests": b.companions,
                "note_to_host": b.request_note, "booked_at": _iso(b.created_at),
                "checked_in_at": _iso(b.checked_in_at),
            }
            for b, title, tier in bookings
        ],  # fmt: skip
        "payments": [
            {"amount_paise": p.amount_paise, "status": p.status.value, "at": _iso(p.created_at),
             "reference": p.gateway_payment_id}
            for (p,) in payments
        ],  # fmt: skip
        "refunds": [
            {"amount_paise": r.amount_paise, "status": r.status.value, "reason": r.reason.value,
             "at": _iso(r.created_at)}
            for (r,) in refunds
        ],  # fmt: skip
        "wallet_history": [
            {"change_paise": c.delta_paise, "reason": c.reason.value, "at": _iso(c.created_at)}
            for (c,) in credit
        ],  # fmt: skip
        "parties_you_hosted": [
            {"title": p.title, "status": p.status.value, "starts_at": _iso(p.start_at),
             "area": p.area_label}
            for (p,) in hosted
        ],  # fmt: skip
        "payouts": [
            {"amount_paise": p.amount_paise, "status": p.status.value, "paid_at": _iso(p.paid_at),
             "reference": p.payment_reference}
            for (p,) in payouts
        ],  # fmt: skip
        "payout_account": {"upi_id": account.payout_handle} if account else None,
        "messages_you_sent": [
            {"party": title, "text": m.body, "at": _iso(m.created_at)} for m, title in sent
        ],
        "support": {
            "conversations": [
                {"subject": t.subject, "category": t.category.value, "status": t.status.value}
                for (t,) in tickets
            ],
            "messages": [
                {"conversation": subject, "from_us": m.from_staff, "text": m.text,
                 "at": _iso(m.created_at)}
                for m, subject in support_msgs
            ],
        },  # fmt: skip
        "reviews_you_wrote": [
            {"stars": r.stars, "text": r.text, "at": _iso(r.created_at)} for (r,) in reviews
        ],
        "reports_you_filed": [
            {"category": r.category.value, "details": r.details, "status": r.status.value,
             "at": _iso(r.created_at)}
            for (r,) in reports
        ],  # fmt: skip
        "photos_you_posted": [
            {"party": title, "caption": m.caption, "at": _iso(m.created_at)}
            for m, title in memories
        ],
        "saved_parties": [t for (t,) in saved],
        "hosts_you_follow": [u for (u,) in following],
        "people_you_blocked": [u for (u,) in blocked],
        "alerts": [
            {"title": n.title, "text": n.body, "at": _iso(n.created_at)} for (n,) in notes
        ],
    }  # fmt: skip
