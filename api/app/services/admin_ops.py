"""Admin tools. Every state change here writes an audit row in the same transaction."""

import uuid

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.audit import AuditLog
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    ProfileStatus,
    RefundReason,
    ReportStatus,
    Role,
)
from app.models.party import Party, TicketTier
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.review import Report
from app.models.user import RefreshToken, User
from app.schemas.admin import AdminPayout, AdminReport, AdminUser, AuditRow, RefundOut
from app.services import refunds
from app.services.audit import write_audit


async def search_users(session: AsyncSession, q: str | None, limit: int = 50) -> list[AdminUser]:
    query = select(User, Profile).join(Profile, Profile.user_id == User.id)
    if q and q.strip():
        term = q.strip()
        query = query.where(
            or_(
                User.email.icontains(term, autoescape=True),
                Profile.username.icontains(term, autoescape=True),
                Profile.full_name.icontains(term, autoescape=True),
            )
        )
    rows = await session.execute(query.order_by(User.created_at.desc(), User.id).limit(limit))
    return [
        AdminUser(
            id=u.id,
            username=p.username,
            email=u.email,
            full_name=p.full_name,
            role=u.role,
            status=p.status,
            verification_status=p.verification_status,
            is_host=p.is_host,
            strikes=p.strikes,
            created_at=u.created_at,
        )  # fmt: skip
        for u, p in rows.all()
    ]


async def set_suspended(
    session: AsyncSession, admin_id: uuid.UUID, user_id: uuid.UUID, *, suspend: bool, reason: str
) -> None:
    """One switch for everything: a suspended person cannot sign in, book or host (the same profile
    status is checked on every request), and their live listings drop out of the feed."""
    row = (
        await session.execute(
            select(User, Profile)
            .join(Profile, Profile.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    if row is None:
        raise ApiError(404, "not_found", "Person not found.")
    user, profile = row
    if user.role == Role.admin or user.id == admin_id:
        raise ApiError(403, "cannot_suspend", "Admins cannot be suspended.")
    wanted = ProfileStatus.suspended if suspend else ProfileStatus.active
    if profile.status == wanted:
        raise ApiError(409, "no_change", "The account is already in that state.")
    profile.status = wanted
    if suspend:  # end every signed-in session as well as blocking new ones
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=clock.utcnow())
        )
    await write_audit(
        session,
        admin_id,
        "user.suspend" if suspend else "user.unsuspend",
        "user",
        user_id,
        {"reason": reason},
    )


async def audit_log(session: AsyncSession, action: str | None, limit: int = 100) -> list[AuditRow]:
    q = select(AuditLog, Profile.username).join(Profile, Profile.user_id == AuditLog.actor_id)
    if action:
        q = q.where(AuditLog.action == action)
    rows = await session.execute(
        q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    )
    return [
        AuditRow(
            id=a.id,
            actor=name,
            action=a.action,
            target_type=a.target_type,
            target_id=a.target_id,
            data=a.data,
            created_at=a.created_at,
        )
        for a, name in rows.all()
    ]


async def list_reports(session: AsyncSession, status: ReportStatus | None) -> list[AdminReport]:
    reporter = select(Profile.user_id, Profile.username).subquery("reporter")
    subject = select(Profile.user_id, Profile.username).subquery("subject")
    q = (
        select(Report, reporter.c.username, subject.c.username, Party.title)
        .join(reporter, reporter.c.user_id == Report.reporter_id)
        .outerjoin(subject, subject.c.user_id == Report.subject_id)
        .outerjoin(Party, Party.id == Report.party_id)
    )
    if status:
        q = q.where(Report.status == status)
    rows = await session.execute(
        q.order_by(Report.urgent.desc(), Report.created_at.desc(), Report.id).limit(200)
    )
    return [
        AdminReport(
            id=r.id,
            category=r.category,
            details=r.details,
            urgent=r.urgent,
            status=r.status,
            reporter=by,
            subject=about,
            party_id=r.party_id,
            party_title=title,
            created_at=r.created_at,
            admin_notes=r.admin_notes,
        )  # fmt: skip
        for r, by, about, title in rows.all()
    ]


async def resolve_report(
    session: AsyncSession, admin_id: uuid.UUID, report_id: uuid.UUID, outcome: str, notes: str
) -> None:
    report = await session.get(Report, report_id)
    if report is None:
        raise ApiError(404, "not_found", "Report not found.")
    if report.status != ReportStatus.open:
        raise ApiError(409, "already_closed", "This report is already closed.")
    report.status = ReportStatus.resolved if outcome == "resolved" else ReportStatus.dismissed
    report.admin_notes = notes
    await write_audit(session, admin_id, f"report.{outcome}", "report", report_id, {"notes": notes})


async def refund_booking_as_admin(
    session: AsyncSession, admin_id: uuid.UUID, booking_id: uuid.UUID, reason: str
) -> RefundOut:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ApiError(404, "not_found", "Booking not found.")
    previous = booking.status
    result = await refunds.refund_booking(session, booking_id, RefundReason.admin)
    booking.status = BookingStatus.refunded
    if previous == BookingStatus.confirmed:  # the seat goes back on sale
        await session.execute(
            update(TicketTier)
            .where(TicketTier.id == booking.tier_id, TicketTier.sold >= booking.quantity)
            .values(sold=TicketTier.sold - booking.quantity)
        )
    await write_audit(
        session,
        admin_id,
        "booking.refund",
        "booking",
        booking_id,
        {"reason": reason, "paise": result.amount_paise},
    )
    return RefundOut(booking_id=booking_id, refunded_paise=result.amount_paise)


async def list_payouts(session: AsyncSession) -> list[AdminPayout]:
    rows = await session.execute(
        select(Payout, Party, Profile.username)
        .join(Party, Party.id == Payout.party_id)
        .join(Profile, Profile.user_id == Payout.host_id)
        .order_by(Payout.release_after.desc(), Payout.id)
        .limit(200)
    )
    return [
        AdminPayout(
            id=p.id,
            party_id=party.id,
            party_title=party.title,
            party_status=party.status,
            host=host,
            amount_paise=p.amount_paise,
            status=p.status,
            release_after=p.release_after,
            released_at=p.released_at,
        )  # fmt: skip
        for p, party, host in rows.all()
    ]
