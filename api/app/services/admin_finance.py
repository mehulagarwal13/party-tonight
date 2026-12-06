"""The admin Finance screen: the ledger balances, the reconciliation, and the payout actions."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import ApiError
from app.models.enums import PayoutStatus
from app.models.party import Party
from app.models.payout import Payout
from app.models.profile import Profile
from app.schemas.finance import FinancePayout, FinanceSummary, Reconcile, StatusTotal
from app.services import ledger, settings
from app.services.audit import write_audit


def _row(p: Payout, title: str, host: str, ceiling: int) -> FinancePayout:
    return FinancePayout(
        id=p.id, party_title=title, host=host, amount_paise=p.amount_paise, tds_paise=p.tds_paise,
        status=p.status, released_at=p.released_at, paid_at=p.paid_at,
        payment_reference=p.payment_reference, attempts=p.attempts, last_error=p.last_error,
        next_attempt_at=p.next_attempt_at,
        needs_approval=p.amount_paise > ceiling and p.approved_at is None
        and p.status in (PayoutStatus.released, PayoutStatus.failed),
    )  # fmt: skip


async def payouts(
    session: AsyncSession, status: PayoutStatus | None = None, awaiting_approval: bool = False,
    limit: int = 200,
) -> list[FinancePayout]:  # fmt: skip
    ceiling = await settings.get_int(session, "auto_payout_max_paise")
    q = (
        select(Payout, Party.title, Profile.full_name)
        .join(Party, Party.id == Payout.party_id)
        .join(Profile, Profile.user_id == Payout.host_id)
        .order_by(Payout.release_after.desc(), Payout.id)
        .limit(limit)
    )
    if status:
        q = q.where(Payout.status == status)
    if awaiting_approval:
        q = q.where(
            Payout.status.in_([PayoutStatus.released, PayoutStatus.failed]),
            Payout.amount_paise > ceiling,
            Payout.approved_at.is_(None),
        )
    return [_row(p, t, h, ceiling) for p, t, h in (await session.execute(q)).all()]


async def summary(session: AsyncSession) -> FinanceSummary:
    await ledger.post_missing(session)  # never show numbers that miss an event
    b = await ledger.balances(session)
    rec = await ledger.reconcile(session)
    totals = await session.execute(
        select(Payout.status, func.count(), func.coalesce(func.sum(Payout.amount_paise), 0))
        .where(Payout.amount_paise > 0)
        .group_by(Payout.status)
    )
    by_status = {s.value: StatusTotal(count=0, paise=0) for s in PayoutStatus}
    for status, n, paise in totals.all():
        by_status[status.value] = StatusTotal(count=n, paise=int(paise))
    return FinanceSummary(
        collected_paise=-b["gateway_in"],
        refunded_paise=b["refunds_out"],
        chargebacks_paise=b["chargebacks_out"],
        escrow_paise=b["escrow"],
        owed_to_hosts_paise=b["host_payable"],
        paid_out_paise=b["gateway_out"],
        revenue_paise=b["platform_revenue"],
        withheld_paise=b["tds_withheld"],
        promo_funded_paise=-b["platform_promo"],
        reconcile=Reconcile(
            ok=rec.ok,
            difference_paise=rec.difference_paise,
            expected_held_paise=rec.expected_held_paise,
            ledger_held_paise=rec.ledger_held_paise,
        ),  # fmt: skip
        payout_mode=await settings.get_payout_mode(session),
        auto_payout_max_paise=await settings.get_int(session, "auto_payout_max_paise"),
        tds_bps=await settings.get_int(session, "tds_bps"),
        payouts_by_status=by_status,
        failed=await payouts(session, PayoutStatus.failed, limit=50),
        awaiting_approval=await payouts(session, awaiting_approval=True, limit=50),
    )


async def retry(
    session: AsyncSession, admin_id: uuid.UUID, payout_id: uuid.UUID, reason: str
) -> None:
    """A failed transfer goes back to `released` with a fresh set of automatic attempts. In manual
    mode it simply shows up in the CSV again. Never touches a payout that is paid or in flight."""
    payout = await session.get(Payout, payout_id)
    if payout is None:
        raise ApiError(404, "not_found", "Payout not found.")
    done = await session.execute(
        update(Payout)
        .where(Payout.id == payout_id, Payout.status == PayoutStatus.failed)
        .values(
            status=PayoutStatus.released, retry_from=payout.attempts, next_attempt_at=None,
            gateway_ref=None,
        )
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    if not done.rowcount:  # type: ignore[attr-defined]
        raise ApiError(409, "not_failed", "Only a failed payout can be retried.")
    await write_audit(session, admin_id, "payout.retry", "payout", payout_id, {"reason": reason})


async def approve(
    session: AsyncSession, admin_id: uuid.UUID, payout_id: uuid.UUID, reason: str
) -> None:
    """Allow a payout above the automatic ceiling to be sent. Does not send it: the job does."""
    payout = await session.get(Payout, payout_id)
    if payout is None:
        raise ApiError(404, "not_found", "Payout not found.")
    done = await session.execute(
        update(Payout)
        .where(
            Payout.id == payout_id,
            Payout.status.in_([PayoutStatus.released, PayoutStatus.failed]),
            Payout.approved_at.is_(None),
        )
        .values(approved_by=admin_id, approved_at=clock.utcnow())
        .execution_options(synchronize_session=False)
    )  # fmt: skip
    if not done.rowcount:  # type: ignore[attr-defined]
        raise ApiError(409, "not_approvable", "Only a released or failed payout can be approved.")
    await write_audit(
        session, admin_id, "payout.approve", "payout", payout_id,
        {"reason": reason, "paise": payout.amount_paise},
    )  # fmt: skip
