"""Things a host takes away: the guest list as a spreadsheet, and an earnings statement."""

import csv
import io
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.timewin import IST
from app.models.booking import Booking
from app.models.enums import BookingStatus, PartyStatus, PayoutStatus
from app.models.host_account import HostAccount
from app.models.party import Party, TicketTier
from app.models.payout import Payout
from app.models.profile import Profile
from app.schemas.host_extras import Checklist, ChecklistStep, Earnings, EarningsRow
from app.services import cohosts
from app.services.payouts import Money, party_money

LIST_STATUSES = (
    BookingStatus.requested,
    BookingStatus.pending_payment,
    BookingStatus.confirmed,
    BookingStatus.checked_in,
    BookingStatus.completed,
)


def safe(cell: object) -> str:
    """Spreadsheets run anything that starts with = + - @ as a formula. A guest chooses their
    own companions' names, so every text cell is defanged before it is written."""
    text = "" if cell is None else str(cell)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _csv(rows: list[list[object]]) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    for row in rows:
        w.writerow([safe(c) if isinstance(c, str) else c for c in row])
    return out.getvalue()


async def guests_csv(
    session: AsyncSession, user_id: uuid.UUID, party_id: uuid.UUID
) -> tuple[str, str]:
    """(file name, csv). Only first names and what the host already sees: no contact details."""
    party = await cohosts.staff_party(session, user_id, party_id)
    rows = (
        await session.execute(
            select(Booking, Profile, TicketTier.name)
            .join(Profile, Profile.user_id == Booking.guest_id)
            .join(TicketTier, TicketTier.id == Booking.tier_id)
            .where(Booking.party_id == party_id, Booking.status.in_(LIST_STATUSES))
            .order_by(Booking.created_at, Booking.id)
        )
    ).all()
    table: list[list[object]] = [
        ["First name", "Seats", "Ticket", "Status", "With", "Checked in (IST)", "Note to host"]
    ]
    for b, p, tier in rows:
        at = b.checked_in_at.astimezone(IST).strftime("%Y-%m-%d %H:%M") if b.checked_in_at else ""
        table.append(
            [
                p.full_name.split()[0],
                b.quantity,
                tier,
                b.status.value,
                ", ".join(b.companions or []),
                at,
                b.request_note or "",
            ]
        )
    plain = "".join(
        c if c in "abcdefghijklmnopqrstuvwxyz0123456789" else "-" for c in party.title.lower()
    )
    slug = "-".join(w for w in plain.split("-") if w)[:40] or "party"  # headers are latin-1
    return f"guests-{slug}.csv", _csv(table)


def fy_bounds(start_year: int) -> tuple[datetime, datetime]:
    """An Indian financial year: 1 April to 31 March, in India time."""
    return (
        datetime(start_year, 4, 1, tzinfo=IST).astimezone(UTC),
        datetime(start_year + 1, 4, 1, tzinfo=IST).astimezone(UTC),
    )


def current_fy(now: datetime) -> int:
    local = now.astimezone(IST)
    return local.year if local.month >= 4 else local.year - 1


async def earnings(session: AsyncSession, host_id: uuid.UUID, fy: int | None) -> Earnings:
    fy = current_fy(clock.utcnow()) if fy is None else fy
    start, end = fy_bounds(fy)
    parties = (
        await session.scalars(
            select(Party)
            .where(
                Party.host_id == host_id,
                Party.status == PartyStatus.completed,
                Party.end_at >= start,
                Party.end_at < end,
            )
            .order_by(Party.end_at)
        )
    ).all()
    ids = [p.id for p in parties]
    money = await party_money(session, ids)
    payouts = {
        p.party_id: p
        for p in (await session.scalars(select(Payout).where(Payout.party_id.in_(ids)))).all()
    }
    rows = []
    for p in parties:
        m = money.get(p.id) or Money()
        pay = payouts.get(p.id)
        sent = pay is not None and pay.status == PayoutStatus.paid
        if m.net_paise == 0 and not sent:
            continue
        # What was really transferred is the stored payout, not today's recalculation: a booking
        # refunded later must not make money that was already paid disappear from the statement.
        net = pay.amount_paise if sent and pay is not None else m.net_paise
        rows.append(
            EarningsRow(
                party_id=p.id,
                title=p.title,
                date=p.start_at,
                seats=m.seats,
                ticket_paise=m.gross_paise,
                commission_paise=max(0, m.gross_paise - (m.net_paise - m.topup_paise)),
                platform_topup_paise=m.topup_paise,
                net_paise=net,
                tds_paise=pay.tds_paise if pay else 0,
                payout_status=pay.status.value if pay else "none",
                paid_at=pay.paid_at if pay else None,
                reference=pay.payment_reference if pay else None,
            )
        )
    return Earnings(
        fy_label=f"{fy}-{str(fy + 1)[2:]}",
        rows=rows,
        ticket_paise=sum(r.ticket_paise for r in rows),
        commission_paise=sum(r.commission_paise for r in rows),
        platform_topup_paise=sum(r.platform_topup_paise for r in rows),
        net_paise=sum(r.net_paise for r in rows),
        tds_paise=sum(r.tds_paise for r in rows),
        paid_paise=sum(r.net_paise for r in rows if r.payout_status == "paid"),
    )


def earnings_csv(e: Earnings) -> str:
    rupees = lambda paise: f"{paise / 100:.2f}"  # noqa: E731
    table: list[list[object]] = [
        [
            "Party",
            "Date",
            "Seats",
            "Ticket money (Rs)",
            "Commission (Rs)",
            "Platform-funded discounts added (Rs)",
            "Net to you (Rs)",
            "TDS withheld (Rs)",
            "Payout",
            "Paid on",
            "Bank reference",
        ]
    ]
    for r in e.rows:
        table.append(
            [
                r.title,
                r.date.astimezone(IST).strftime("%Y-%m-%d") if r.date else "",
                r.seats,
                rupees(r.ticket_paise),
                rupees(r.commission_paise),
                rupees(r.platform_topup_paise),
                rupees(r.net_paise),
                rupees(r.tds_paise),
                r.payout_status,
                r.paid_at.astimezone(IST).strftime("%Y-%m-%d") if r.paid_at else "",
                r.reference or "",
            ]
        )
    table.append(
        [
            f"Total {e.fy_label}",
            "",
            "",
            rupees(e.ticket_paise),
            rupees(e.commission_paise),
            rupees(e.platform_topup_paise),
            rupees(e.net_paise),
            rupees(e.tds_paise),
            "",
            "",
            "",
        ]
    )
    return _csv(table)


async def checklist(session: AsyncSession, user_id: uuid.UUID) -> Checklist:
    """What is left before this person's first booking. Computed from real state each time."""
    from app.models.enums import VerificationStatus
    from app.models.user import User

    user = await session.get(User, user_id)
    profile = await session.get(Profile, user_id)
    account = await session.get(HostAccount, user_id)
    parties = (await session.scalars(select(Party).where(Party.host_id == user_id))).all()
    submitted = [p for p in parties if p.status != PartyStatus.draft]
    live = [p for p in parties if p.status in (PartyStatus.live, PartyStatus.completed)]
    booked = False
    if live:
        booked = (
            await session.scalar(
                select(Booking.id).where(
                    Booking.party_id.in_([p.id for p in live]),
                    Booking.status.in_(
                        (BookingStatus.confirmed, BookingStatus.checked_in, BookingStatus.completed)
                    ),
                )
            )
        ) is not None
    steps = [
        ChecklistStep(
            key="identity",
            title="Verify your face",
            detail="A quick live face check so guests can trust who is hosting.",
            done=bool(profile and profile.verification_status == VerificationStatus.verified),
            to="/verify",
        ),
        ChecklistStep(
            key="phone",
            title="Confirm your phone number",
            detail="Guests and our team can reach you if something changes.",
            done=bool(user and user.phone_verified_at),
            to="/verify",
        ),
        ChecklistStep(
            key="agreement",
            title="Accept the host agreement and add your UPI id",
            detail="So we know where to send your earnings.",
            done=bool(account and account.agreement_at and account.payout_handle),
            to="/host",
        ),
        ChecklistStep(
            key="photo",
            title="Add a profile photo",
            detail="Guests book hosts they can see.",
            done=bool(profile and profile.photo_path),
            to="/me/edit",
        ),
        ChecklistStep(
            key="draft",
            title="Create your first party",
            detail="Details, photos, place and tickets.",
            done=bool(parties),
            to="/host/new",
        ),
        ChecklistStep(
            key="submit",
            title="Send it for review",
            detail="Our team checks every new host's listing before it goes live.",
            done=bool(submitted),
            to="/host",
        ),
        ChecklistStep(
            key="live",
            title="Get approved and go live",
            detail="Usually within a day.",
            done=bool(live),
            to="/host",
        ),
        ChecklistStep(
            key="booking",
            title="Get your first booking",
            detail="Share your party link with friends.",
            done=booked,
            to="/host",
        ),
    ]
    done = sum(1 for s in steps if s.done)
    return Checklist(steps=steps, done=done, total=len(steps))
