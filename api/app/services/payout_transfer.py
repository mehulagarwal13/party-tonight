"""Sending released payouts to hosts, automatically.

Status machine: released -> processing -> paid | failed (failed -> processing again, up to
MAX_ATTEMPTS, then it waits for an admin). Three short transactions per payout, with the network
call in between (never inside a database transaction):

1. claim: ONE conditional UPDATE released -> processing. Only the run that wins it sends, so two
   workers can never pay the same payout. The claim is also a lease: `next_attempt_at` says when
   a `processing` payout is stale (the worker crashed, the bank is slow) and is looked at again.
2. send through the gateway with the payout id as the idempotency key. A crash right after this
   leaves the payout `processing`; the stale lease runs it again with the SAME key (or asks the
   gateway for the status when it already gave us a reference), so the host is paid exactly once.
3. mark `paid` with the bank reference, or `failed` with the reason and the next try time.

A payout an admin paid by hand is `paid`, so the claim (which needs released/failed/processing)
can never match it. The webhook path (`apply_payout_event`) is the fast path to `paid` or `failed`.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.payouts import (
    PaymentShare,
    PayoutEvent,
    PayoutGateway,
    PayoutGatewayError,
    PayoutResult,
)
from app.core import clock
from app.core.db import transaction
from app.models.booking import Booking
from app.models.enums import PaymentStatus, PayoutStatus, ProfileStatus
from app.models.host_account import HostAccount
from app.models.payment import Payment, WebhookEvent
from app.models.payout import Payout
from app.models.profile import Profile
from app.models.refund import Refund
from app.services import admin_ops, settings
from app.services.host_trust import PAYOUT_HANDLE_COOLDOWN

log = logging.getLogger("transfers")

MAX_ATTEMPTS = 5
BACKOFF = (timedelta(minutes=5), timedelta(minutes=15), timedelta(hours=1), timedelta(hours=4))
LEASE = timedelta(minutes=15)  # a `processing` payout older than this is looked at again
BATCH = 50
_FRESH = (PayoutStatus.released, PayoutStatus.failed)  # claiming these starts a new attempt


def idempotency_key(payout_id: uuid.UUID, attempts: int) -> str:
    """The payout id itself for the first attempt. After a refused attempt the gateway would hand
    back the same refusal for the same key, so each new attempt gets its own."""
    return str(payout_id) if attempts <= 1 else f"{payout_id}:{attempts}"


def _needs_approval(ceiling: int) -> object:
    return and_(Payout.amount_paise > ceiling, Payout.approved_at.is_(None))


async def due_ids(
    session: AsyncSession, now: datetime, *, auto: bool, ceiling: int
) -> list[uuid.UUID]:
    """What the job looks at: stale `processing` payouts always (a webhook may have been missed,
    even if the switch is now manual), and in auto mode released and retryable-failed payouts
    that do not wait for an approval."""
    cases = [and_(Payout.status == PayoutStatus.processing, Payout.next_attempt_at <= now)]
    if auto:
        ok = ~_needs_approval(ceiling)  # type: ignore[operator]
        cases.append(and_(Payout.status == PayoutStatus.released, ok))
        cases.append(
            and_(
                Payout.status == PayoutStatus.failed,
                Payout.attempts - Payout.retry_from < MAX_ATTEMPTS,
                Payout.next_attempt_at <= now,
                ok,
            )
        )  # fmt: skip
    return list(
        (
            await session.scalars(
                select(Payout.id)
                .where(Payout.amount_paise > 0, Payout.paid_at.is_(None), or_(*cases))
                .order_by(Payout.release_after, Payout.id)
                .limit(BATCH)
            )
        ).all()
    )


async def _host_problem(session: AsyncSession, payout: Payout, now: datetime) -> str | None:
    """Why this host cannot be paid right now, or None. The same safety rules as the release."""
    account = await session.get(HostAccount, payout.host_id)
    if account is None or not account.payout_handle:
        return "The host has not added a payout handle."
    changed = account.payout_handle_changed_at
    if changed is not None and now < changed + PAYOUT_HANDLE_COOLDOWN:
        return "The host changed their payout handle recently."
    profile = await session.get(Profile, payout.host_id)
    if profile is None or profile.status != ProfileStatus.active:
        return "The host account is not active."
    return None


async def _shares(session: AsyncSession, party_id: uuid.UUID, amount: int) -> list[PaymentShare]:
    """Route only: pay the host out of the party's guest payments, oldest first, never more than
    what is left of each after refunds."""
    rows = (
        await session.execute(
            select(
                Payment.gateway_payment_id,
                Payment.amount_paise,
                select(func.coalesce(func.sum(Refund.amount_paise), 0))
                .where(Refund.payment_id == Payment.id)
                .correlate(Payment)
                .scalar_subquery(),
            )  # fmt: skip
            .join(Booking, Booking.id == Payment.booking_id)
            .where(
                Booking.party_id == party_id,
                Payment.status.in_([PaymentStatus.captured, PaymentStatus.partially_refunded]),
                Payment.gateway_payment_id.is_not(None),
            )
            .order_by(Payment.created_at, Payment.id)
        )
    ).all()
    out: list[PaymentShare] = []
    left = amount
    for pid, paid, refunded in rows:
        take = min(left, paid - int(refunded or 0))
        if take > 0 and pid:
            out.append(PaymentShare(pid, take))
            left -= take
    return out if left == 0 else []


async def _claim(session: AsyncSession, payout_id: uuid.UUID, now: datetime) -> Payout | None:
    fresh = Payout.status.in_(_FRESH)
    won = await session.execute(
        update(Payout)
        .where(
            Payout.id == payout_id,
            Payout.amount_paise > 0,
            Payout.paid_at.is_(None),
            or_(
                Payout.status == PayoutStatus.released,
                and_(
                    Payout.status == PayoutStatus.failed,
                    Payout.attempts - Payout.retry_from < MAX_ATTEMPTS,
                    Payout.next_attempt_at <= now,
                ),
                and_(Payout.status == PayoutStatus.processing, Payout.next_attempt_at <= now),
            ),
        )
        .values(
            status=PayoutStatus.processing,
            attempts=case((fresh, Payout.attempts + 1), else_=Payout.attempts),
            gateway_ref=case((fresh, None), else_=Payout.gateway_ref),
            next_attempt_at=now + LEASE,
        )
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    if not won.rowcount:  # type: ignore[attr-defined]
        return None
    return await session.scalar(
        select(Payout).where(Payout.id == payout_id).execution_options(populate_existing=True)
    )


async def mark_paid_by_system(
    session: AsyncSession, payout_id: uuid.UUID, reference: str, now: datetime,
    from_statuses: tuple[PayoutStatus, ...] = (PayoutStatus.processing,),
) -> bool:  # fmt: skip
    """processing -> paid, once. The host gets the same notification as for a hand payment."""
    flipped = await session.execute(
        update(Payout)
        .where(Payout.id == payout_id, Payout.status.in_(from_statuses), Payout.paid_at.is_(None))
        .values(
            status=PayoutStatus.paid, paid_at=now, payment_reference=reference[:64],
            last_error=None, next_attempt_at=None,
        )
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    if not flipped.rowcount:  # type: ignore[attr-defined]
        return False
    payout = await session.scalar(
        select(Payout).where(Payout.id == payout_id).execution_options(populate_existing=True)
    )
    assert payout is not None
    await admin_ops.notify_paid(session, payout, reference)
    return True


async def _mark_failed(
    session: AsyncSession, payout_id: uuid.UUID, error: str, now: datetime, gateway_ref: str | None
) -> None:
    payout = await session.get(Payout, payout_id, populate_existing=True)
    if payout is None or payout.status != PayoutStatus.processing:
        return
    tries = payout.attempts - payout.retry_from  # automatic attempts since the last admin retry
    retry = tries < MAX_ATTEMPTS
    payout.status = PayoutStatus.failed
    payout.last_error = error[:300]
    payout.gateway_ref = gateway_ref or payout.gateway_ref
    payout.next_attempt_at = now + BACKOFF[min(tries, len(BACKOFF)) - 1] if retry else None
    await session.flush()


async def _finish(
    session: AsyncSession, payout_id: uuid.UUID, result: PayoutResult, now: datetime
) -> str:
    if result.status == "processed":
        paid = await mark_paid_by_system(
            session, payout_id, result.utr or result.gateway_ref or str(payout_id), now
        )
        return "paid" if paid else "skipped"
    if result.status == "pending":  # accepted; the webhook or the next lease check settles it
        await session.execute(
            update(Payout)
            .where(Payout.id == payout_id, Payout.status == PayoutStatus.processing)
            .values(
                gateway_ref=func.coalesce(result.gateway_ref, Payout.gateway_ref),
                next_attempt_at=now + LEASE,
                last_error=result.error[:300] if result.error else None,
            )
            .execution_options(synchronize_session=False)
        )
        return "pending"
    await _mark_failed(
        session, payout_id, result.error or "The transfer failed.", now, result.gateway_ref
    )
    return "failed"


async def transfer_one(payout_id: uuid.UUID, gateway: PayoutGateway, now: datetime) -> str:
    """paid | pending | failed | skipped for one payout. Safe to call twice at once."""
    async with transaction() as s:
        payout = await s.get(Payout, payout_id)
        if payout is None:
            return "skipped"
        if payout.status in _FRESH:  # a stale claim was already vetted; a retry is vetted again
            problem = await _host_problem(s, payout, now)
            if problem:
                if payout.last_error != problem:
                    payout.last_error = problem
                return "skipped"
        claimed = await _claim(s, payout_id, now)
        if claimed is None:
            return "skipped"
        account = await s.get(HostAccount, claimed.host_id)
        profile = await s.get(Profile, claimed.host_id)
        assert account is not None and profile is not None
        shares = (
            await _shares(s, claimed.party_id, claimed.amount_paise - claimed.tds_paise)
            if gateway.needs_payments
            else []
        )
        amount, attempts, ref = (
            claimed.amount_paise - claimed.tds_paise,
            claimed.attempts,
            claimed.gateway_ref,
        )
        host_id, name, handle = claimed.host_id, profile.full_name, account.payout_handle or ""
        recipient = account.payout_fund_account_id
        if gateway.recipient_per_handle and account.payout_fund_account_handle != handle:
            recipient = None
    try:
        if ref:  # the gateway already has it: ask, never send again
            result = await gateway.status(ref)
        else:
            if recipient is None:
                recipient = await gateway.recipient(host_id=host_id, name=name, upi_id=handle)
                async with transaction() as s:
                    row = await s.get(HostAccount, host_id)
                    assert row is not None
                    row.payout_fund_account_id = recipient
                    row.payout_fund_account_handle = handle
            result = await gateway.send(
                payout_id=payout_id, recipient_id=recipient, amount_paise=amount,
                idempotency_key=idempotency_key(payout_id, attempts), payments=shares,
            )  # fmt: skip
    except PayoutGatewayError as exc:
        # No clear answer means the money may have gone: stay `processing` with the same attempt,
        # so the lease check asks again (by ref) or re-sends with the same idempotency key.
        result = PayoutResult("pending" if exc.uncertain or ref else "failed", error=str(exc))
    except Exception as exc:  # never let one payout stop the others
        log.exception("transfer of %s failed unexpectedly", payout_id)
        result = PayoutResult("pending", error=f"Unexpected error: {type(exc).__name__}")
    async with transaction() as s:
        return await _finish(s, payout_id, result, now)


async def transfer_due(gateway: PayoutGateway, now: datetime | None = None) -> dict[str, int]:
    """One pass of the job. In manual mode it only settles payouts already in flight."""
    now = now or clock.utcnow()
    async with transaction() as s:
        auto = await settings.get_payout_mode(s) == "auto"
        ids = await due_ids(
            s, now, auto=auto, ceiling=await settings.get_int(s, "auto_payout_max_paise")
        )
    counts = {"paid": 0, "pending": 0, "failed": 0, "skipped": 0}
    for payout_id in ids:
        counts[await transfer_one(payout_id, gateway, now)] += 1
    return counts


async def apply_payout_event(session: AsyncSession, event: PayoutEvent) -> str:
    """A signed gateway webhook. The fast path to paid or failed; replays change nothing."""
    try:
        async with session.begin_nested():
            session.add(WebhookEvent(provider="razorpayx", event_id=event.event_id))
    except IntegrityError:
        return "duplicate"
    payout = await session.get(Payout, event.payout_id)
    if payout is None:
        return "ignored"
    now = clock.utcnow()
    if event.status == "processed":
        live = (PayoutStatus.processing, PayoutStatus.failed, PayoutStatus.released)
        await mark_paid_by_system(session, payout.id, event.utr or event.gateway_ref, now, live)
    elif payout.status == PayoutStatus.paid:
        payout.last_error = "The bank sent this money back after it was paid: check by hand."
    elif (
        payout.status == PayoutStatus.processing
        and payout.gateway_ref is not None
        and payout.gateway_ref == event.gateway_ref
    ):
        # Only for the attempt in flight: a late event for an earlier attempt changes nothing.
        await _mark_failed(
            session, payout.id, event.error or "The transfer failed.", now, event.gateway_ref
        )
    await session.flush()
    return "processed"
