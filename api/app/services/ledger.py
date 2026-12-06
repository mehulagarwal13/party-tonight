"""The money ledger: what we hold for hosts, what we earned, what went out.

Nothing in the payment, refund or payout code writes to it. `post_missing` scans the source tables
(captured payments, processed refunds, lost chargebacks, released and paid payouts) and posts any
entry that is not there yet, so it is safe to run any number of times, from any number of workers
(the unique key on (source_type, source_id, line) makes a second post impossible). `reconcile`
compares the ledger with the source tables, so a missed posting or a bug shows up as a difference.

Sign: a line is signed; the lines of one source add up to zero. `gateway_in` and `platform_promo`
go negative (money entering the account), the rest go positive.

    held  = escrow (party not yet released) + host_payable (released, not yet sent)
    collected + promo_funded - refunded - chargebacks - paid_out - revenue - withheld == held
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.models.dispute import Dispute
from app.models.enums import DisputeStatus, PaymentStatus, PayoutStatus, RefundStatus
from app.models.ledger import LedgerAccount as A
from app.models.ledger import LedgerEntry
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.refund import Refund

PAID_IN = (PaymentStatus.captured, PaymentStatus.partially_refunded, PaymentStatus.refunded)
RELEASED = (
    PayoutStatus.released,
    PayoutStatus.processing,
    PayoutStatus.failed,
    PayoutStatus.paid,
)
BATCH = 500

Lines = list[tuple[str, A, int]]  # (line name, account, signed paise)


def _missing(source_type: str, source_id: Any) -> ColumnElement[bool]:
    return (
        ~select(LedgerEntry.id)
        .where(LedgerEntry.source_type == source_type, LedgerEntry.source_id == source_id)
        .exists()
    )


async def _post(session: AsyncSession, source_type: str, source_id: uuid.UUID, lines: Lines) -> int:
    """Post the non-zero lines of one source, all or none. 1 if posted, 0 if already there."""
    lines = [line for line in lines if line[2] != 0]
    assert sum(amount for _, _, amount in lines) == 0, "an unbalanced entry"
    try:
        async with session.begin_nested():  # a parallel worker that got here first wins
            for name, account, amount in lines:
                session.add(
                    LedgerEntry(
                        account=account, amount_paise=amount, source_type=source_type,
                        source_id=source_id, line=name,
                    )
                )  # fmt: skip
    except IntegrityError:
        return 0
    return 1


async def _scan[T: Payment | Refund | Dispute | Payout](
    session: AsyncSession,
    source_type: str,
    model: type[T],
    where: Sequence[ColumnElement[bool]],
    lines_for: Callable[[T], Lines],
) -> int:
    posted = 0
    while True:
        rows = (
            await session.scalars(
                select(model).where(*where, _missing(source_type, model.id)).limit(BATCH)  # type: ignore[attr-defined]
            )
        ).all()
        done = 0
        for row in rows:
            done += await _post(session, source_type, row.id, lines_for(row))
        posted += done
        if len(rows) < BATCH or done == 0:
            return posted


def _payment(p: Payment) -> Lines:
    return [("in", A.gateway_in, -p.amount_paise), ("held", A.escrow, p.amount_paise)]


def _refund(r: Refund) -> Lines:
    return [("held", A.escrow, -r.amount_paise), ("out", A.refunds_out, r.amount_paise)]


def _chargeback(d: Dispute) -> Lines:
    return [("held", A.escrow, -d.amount_paise), ("out", A.chargebacks_out, d.amount_paise)]


def _release(p: Payout) -> Lines:
    """On release the party's money leaves escrow: the host's share becomes payable, the rest is
    our revenue. A discount we funded is added to what the host is owed, from `platform_promo`."""
    host_from_guests = p.amount_paise - p.topup_paise
    return [
        ("held", A.escrow, -(p.revenue_paise + host_from_guests)),
        ("revenue", A.platform_revenue, p.revenue_paise),
        ("host", A.host_payable, host_from_guests),
        ("promo_out", A.platform_promo, -p.topup_paise),
        ("promo_in", A.host_payable, p.topup_paise),
    ]


def _paid(p: Payout) -> Lines:
    return [
        ("host", A.host_payable, -p.amount_paise),
        ("out", A.gateway_out, p.amount_paise - p.tds_paise),
        ("tds", A.tds_withheld, p.tds_paise),
    ]


async def post_missing(session: AsyncSession) -> int:
    """Post every entry that is missing. Returns how many sources were posted."""
    n = await _scan(session, "payment", Payment, [Payment.status.in_(PAID_IN)], _payment)
    n += await _scan(
        session, "refund", Refund,
        [Refund.status == RefundStatus.processed, Refund.amount_paise > 0], _refund,
    )  # fmt: skip
    n += await _scan(
        session, "dispute", Dispute,
        [Dispute.status == DisputeStatus.lost, Dispute.amount_paise > 0], _chargeback,
    )  # fmt: skip
    n += await _scan(
        session, "payout_release", Payout,
        [Payout.status.in_(RELEASED), (Payout.amount_paise > 0) | (Payout.revenue_paise > 0)],
        _release,
    )  # fmt: skip
    n += await _scan(
        session, "payout_paid", Payout,
        [Payout.status == PayoutStatus.paid, Payout.amount_paise > 0], _paid,
    )  # fmt: skip
    await session.flush()
    return n


async def balances(session: AsyncSession) -> dict[str, int]:
    """The sum of every account (signed). Accounts with no entries show 0."""
    rows = await session.execute(
        select(LedgerEntry.account, func.sum(LedgerEntry.amount_paise)).group_by(
            LedgerEntry.account
        )
    )
    found = {a.value: int(total) for a, total in rows.all()}
    return {a.value: found.get(a.value, 0) for a in A}


@dataclass(frozen=True)
class Reconciliation:
    difference_paise: int  # what the tables say we should hold, minus what the ledger says
    expected_held_paise: int
    ledger_held_paise: int

    @property
    def ok(self) -> bool:
        return self.difference_paise == 0


async def _sum(session: AsyncSession, column: Any, *where: ColumnElement[bool]) -> int:
    return int(
        (
            await session.execute(select(func.coalesce(func.sum(column), 0)).where(*where))
        ).scalar_one()
    )


async def reconcile(session: AsyncSession) -> Reconciliation:
    """Collected - refunded - paid out - revenue - withheld, computed from the source tables,
    against what the ledger holds (escrow + host_payable). 0 means every rupee is accounted for.
    Run `post_missing` first: an entry that has not been posted yet shows as a difference."""
    collected = await _sum(session, Payment.amount_paise, Payment.status.in_(PAID_IN))
    refunded = await _sum(session, Refund.amount_paise, Refund.status == RefundStatus.processed)
    chargebacks = await _sum(session, Dispute.amount_paise, Dispute.status == DisputeStatus.lost)
    sent = await _sum(
        session, Payout.amount_paise - Payout.tds_paise, Payout.status == PayoutStatus.paid
    )
    withheld = await _sum(session, Payout.tds_paise, Payout.status == PayoutStatus.paid)
    released = (Payout.status.in_(RELEASED), (Payout.amount_paise > 0) | (Payout.revenue_paise > 0))
    revenue = await _sum(session, Payout.revenue_paise, *released)
    promo = await _sum(session, Payout.topup_paise, *released)
    expected = collected + promo - refunded - chargebacks - sent - revenue - withheld
    b = await balances(session)
    held = b[A.escrow] + b[A.host_payable]
    return Reconciliation(expected - held, expected, held)
