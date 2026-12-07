"""Points: earned by going to and hosting parties, inviting friends and writing reviews.

`point_entries` is an append-only ledger with a unique key per fact, so awarding is idempotent and
the award job (workers/points.py) can run twice, or from two workers, and never pays twice. Nothing
in the booking, check-in or party code awards points: the job looks for qualifying facts and pays
the ones that are missing. `points_accounts` caches the totals and is changed in the same
transaction as the entries.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import and_, exists, false, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import clock
from app.core.errors import ApiError
from app.models.booking import Booking
from app.models.enums import (
    BookingStatus,
    CreditReason,
    PartyStatus,
    PaymentStatus,
    ProfileStatus,
    VerificationStatus,
)
from app.models.party import Party
from app.models.payment import Payment
from app.models.points import PointEntry, PointReason, PointsAccount
from app.models.profile import Profile
from app.models.promo import CreditEntry
from app.models.review import Review
from app.schemas.points import (
    AdminPointEntry,
    AdminPointsOut,
    EarnItem,
    HistoryItem,
    LeaderboardOut,
    LeaderRow,
    MeRank,
    MyPointsOut,
    Period,
    RedeemInfo,
    RedeemOut,
    Scope,
)
from app.services.audit import write_audit
from app.services.host_trust import _came
from app.services.levels import TIERS, level_info
from app.services.point_goals import QUESTS, STREAK_BONUS, my_badges, my_quests, my_streak
from app.services.point_ledger import add_entry, ensure_account, window
from app.services.profiles import photo_url

# ---- the rules, in one place ----

ATTENDED_POINTS = 20
FIRST_PARTY_BONUS = 10
HOST_PARTY_POINTS = 50  # a finished party with enough paying guests at the door
HOST_MIN_GUESTS = 3
HOST_GUEST_POINTS = 5
HOST_GUEST_CAP = 20  # per party
REFERRER_POINTS = 100
FRIEND_POINTS = 25
REVIEW_POINTS = 5
REVIEWS_PER_MONTH = 5
REVIEW_SCAN_DAYS = 31  # reviews close 14 days after a party, so never look back further

POINTS_PER_RUPEE = 10
MIN_REDEEM = 100
MONTHLY_REDEEM_PAISE = 50_000  # Rs 500 a month
MONTHLY_REDEEM_POINTS = MONTHLY_REDEEM_PAISE // 100 * POINTS_PER_RUPEE
BOARD_SIZE = 50
LABELS = {
    PointReason.attended: "went to a party",
    PointReason.first_attended: "your very first party",
    PointReason.host_party: "hosted a party that filled up",
    PointReason.host_guests: "guests showed up to your party",
    PointReason.referral_referrer: "a friend you invited came out",
    PointReason.referral_friend: "welcome bonus for joining with a code",
    PointReason.review: "wrote a review",
    PointReason.streak: "going-out streak bonus",
    PointReason.quest: "quest finished",
    PointReason.admin_adjust: "a little something from our team",
    PointReason.revoked: "taken back by our team",
    PointReason.redeemed: "turned into wallet credit",
}
EARN_MORE = (
    EarnItem(title="go to a party", points=ATTENDED_POINTS, text="get checked in at the door."),
    EarnItem(title="your first party", points=FIRST_PARTY_BONUS, text="a one-time welcome bonus."),
    EarnItem(
        title="host a party", points=HOST_PARTY_POINTS,
        text=f"when at least {HOST_MIN_GUESTS} paying guests walk in.",
    ),
    EarnItem(
        title="guests at your door", points=HOST_GUEST_POINTS,
        text=f"for every paying guest who comes, up to {HOST_GUEST_CAP} a party.",
    ),
    EarnItem(
        title="invite a friend", points=REFERRER_POINTS,
        text=f"when they go to their first party. they get {FRIEND_POINTS} too.",
    ),
    EarnItem(
        title="write a review", points=REVIEW_POINTS,
        text=f"up to {REVIEWS_PER_MONTH} reviews a month.",
    ),
    EarnItem(
        title="keep a streak", points=min(STREAK_BONUS.values()),
        text="go out 2, 4 and 8 weeks in a row for bonus points.",
    ),
    EarnItem(
        title="finish a quest", points=min(q.bonus for q in QUESTS),
        text="monthly quests pay a bonus when you finish them.",
    ),
)  # fmt: skip

SCOPE_REASONS: dict[str, tuple[PointReason, ...]] = {
    "hosts": (PointReason.host_party, PointReason.host_guests),
    "guests": (
        PointReason.attended,
        PointReason.first_attended,
        PointReason.review,
        PointReason.referral_referrer,
        PointReason.referral_friend,
    ),
}
SCOPES: tuple[Scope, ...] = ("all", "hosts", "guests")


def _rows(result: Any) -> int:
    return cast("int", result.rowcount)


# ---- the award job: find facts that have no entry yet ----


def _unpaid(user_col: Any, reason: PointReason, ref_col: Any) -> Any:
    """True when this person has no entry of this reason for this fact."""
    return ~exists().where(
        PointEntry.user_id == user_col, PointEntry.reason == reason, PointEntry.ref_id == ref_col
    )


async def award_attended(session: AsyncSession, limit: int = 500) -> int:
    """+20 for each booking checked in at a finished party, unless it was refunded in full."""
    fully_refunded = exists().where(
        Payment.booking_id == Booking.id, Payment.status == PaymentStatus.refunded
    )
    rows = (
        await session.execute(
            select(Booking.id, Booking.guest_id, Party.end_at, Party.start_at)
            .join(Party, Party.id == Booking.party_id)
            .where(
                Booking.status.in_((BookingStatus.checked_in, BookingStatus.completed)),
                Booking.checked_in_at.is_not(None),
                Party.status == PartyStatus.completed,  # never a cancelled or taken-down party
                Booking.guest_id != Party.host_id,
                ~fully_refunded,
                _unpaid(Booking.guest_id, PointReason.attended, Booking.id),
            )
            .order_by(Party.end_at, Booking.id)
            .limit(limit)
        )
    ).all()
    added = 0
    for booking_id, guest_id, end_at, start_at in rows:
        when = end_at or start_at or clock.utcnow()
        added += await add_entry(
            session, guest_id, ATTENDED_POINTS, PointReason.attended, booking_id, when
        )
    return added


async def award_first_party(session: AsyncSession, limit: int = 500) -> int:
    """+10 once, the first time a person has an attended-party entry."""
    had = aliased(PointEntry)
    rows = (
        await session.execute(
            select(PointEntry.user_id, func.min(PointEntry.earned_at))
            .where(
                PointEntry.reason == PointReason.attended,
                ~exists().where(
                    had.user_id == PointEntry.user_id, had.reason == PointReason.first_attended
                ),
            )
            .group_by(PointEntry.user_id)
            .limit(limit)
        )
    ).all()
    added = 0
    for user_id, first_at in rows:  # the person is their own fact: one bonus, ever
        added += await add_entry(
            session, user_id, FIRST_PARTY_BONUS, PointReason.first_attended, user_id, first_at
        )
    return added


async def award_hosts(session: AsyncSession, limit: int = 200) -> int:
    """A finished party pays its host +5 per checked-in guest (up to 20) and, with at least three
    different guests, +50. Only guests who paid count (as for host trust): free tickets handed
    to friends or puppet accounts earn a host nothing."""
    guests = func.count(func.distinct(Booking.guest_id))
    rows = (
        await session.execute(
            select(Party.id, Party.host_id, guests, Party.end_at, Party.start_at)
            .join(Booking, Booking.party_id == Party.id)
            .where(
                Party.status == PartyStatus.completed,
                *_came(paid_only=True),
                _unpaid(Party.host_id, PointReason.host_guests, Party.id),
            )
            .group_by(Party.id, Party.host_id, Party.end_at, Party.start_at)
            .order_by(Party.end_at, Party.id)
            .limit(limit)
        )
    ).all()
    added = 0
    for party_id, host_id, n, end_at, start_at in rows:
        when = end_at or start_at or clock.utcnow()
        if n >= HOST_MIN_GUESTS:
            added += await add_entry(
                session, host_id, HOST_PARTY_POINTS, PointReason.host_party, party_id, when
            )
        added += await add_entry(
            session, host_id, min(n * HOST_GUEST_POINTS, HOST_GUEST_CAP),
            PointReason.host_guests, party_id, when,
        )  # fmt: skip
    return added


async def award_referrals(session: AsyncSession, limit: int = 200) -> int:
    """+100 to the person who invited and +25 to the friend, when the referral reward has fired
    (Profile.referral_rewarded_at: the friend came to a finished paid party)."""
    rows = (
        await session.execute(
            select(Profile.user_id, Profile.referred_by, Profile.referral_rewarded_at)
            .where(
                Profile.referred_by.is_not(None),
                Profile.referral_rewarded_at.is_not(None),
                _unpaid(Profile.user_id, PointReason.referral_friend, Profile.user_id),
            )
            .order_by(Profile.referral_rewarded_at)
            .limit(limit)
        )
    ).all()
    added = 0
    for friend_id, referrer_id, when in rows:
        assert referrer_id is not None and when is not None  # the query only returns these
        added += await add_entry(
            session, friend_id, FRIEND_POINTS, PointReason.referral_friend, friend_id, when
        )
        added += await add_entry(
            session, referrer_id, REFERRER_POINTS, PointReason.referral_referrer, friend_id, when
        )
    return added


async def award_reviews(session: AsyncSession, now: datetime, limit: int = 500) -> int:
    """+5 per review, for the first five an author wrote in a calendar month. Whether a review is
    among the first five is read from the reviews themselves, so the cap cannot be beaten by two
    jobs running at once (both reach the same answer and the unique key stops a second payment)."""
    rows = (
        await session.execute(
            select(Review.id, Review.author_id, Review.created_at)
            .where(
                Review.created_at >= now - timedelta(days=REVIEW_SCAN_DAYS),
                _unpaid(Review.author_id, PointReason.review, Review.id),
            )
            .order_by(Review.created_at.desc())  # fresh ones first: capped ones cannot crowd them
            .limit(limit)
        )
    ).all()
    allowed: dict[tuple[uuid.UUID, datetime], set[uuid.UUID]] = {}
    added = 0
    for review_id, author_id, created in rows:
        start, end = window("month", created)
        assert start is not None
        if (author_id, start) not in allowed:
            allowed[author_id, start] = set(
                (
                    await session.scalars(
                        select(Review.id)
                        .where(
                            Review.author_id == author_id,
                            Review.created_at >= start,
                            Review.created_at < end,
                        )
                        .order_by(Review.created_at, Review.id)
                        .limit(REVIEWS_PER_MONTH)
                    )
                ).all()
            )
        if review_id in allowed[author_id, start]:
            added += await add_entry(
                session, author_id, REVIEW_POINTS, PointReason.review, review_id, created
            )
    return added


# ---- the leaderboard ----


def _in_scope(scope: str) -> Any:
    """Entries that count on this board. Spending never does. A takedown by our team counts on
    the board of the entry it takes back."""
    if scope == "all":
        return PointEntry.reason != PointReason.redeemed
    reasons = SCOPE_REASONS[scope]
    original = aliased(PointEntry)
    taken_back = and_(
        PointEntry.reason == PointReason.revoked,
        exists().where(original.id == PointEntry.ref_id, original.reason.in_(reasons)),
    )
    return or_(PointEntry.reason.in_(reasons), taken_back)


def _in_window(start: datetime | None, end: datetime | None) -> list[Any]:
    if start is None or end is None:
        return []
    return [PointEntry.earned_at >= start, PointEntry.earned_at < end]


def _scores(scope: str, start: datetime | None, end: datetime | None, city: str | None) -> Any:
    """Per person: score, and when they last gained (who got there first wins a tie). One indexed
    aggregate; suspended, deleted and opted-out people never appear."""
    q = (
        select(
            PointEntry.user_id.label("user_id"),
            func.sum(PointEntry.points).label("score"),
            func.max(PointEntry.earned_at).label("reached"),
        )
        .join(Profile, Profile.user_id == PointEntry.user_id)
        .outerjoin(PointsAccount, PointsAccount.user_id == PointEntry.user_id)
        .where(
            _in_scope(scope),
            *_in_window(start, end),
            Profile.status == ProfileStatus.active,
            or_(PointsAccount.hidden.is_(None), PointsAccount.hidden == false()),
        )
        .group_by(PointEntry.user_id)
        .having(func.sum(PointEntry.points) > 0)
    )
    if city:
        q = q.where(func.lower(Profile.city) == city.strip().lower())
    return q


async def _page(
    session: AsyncSession, scores: Any, offset: int, limit: int, me: uuid.UUID | None
) -> list[LeaderRow]:
    s = scores.subquery()
    rows = (
        await session.execute(
            select(s.c.score, Profile, func.coalesce(PointsAccount.lifetime, 0))
            .select_from(s)
            .join(Profile, Profile.user_id == s.c.user_id)
            .outerjoin(PointsAccount, PointsAccount.user_id == s.c.user_id)
            .order_by(s.c.score.desc(), s.c.reached, s.c.user_id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return [
        LeaderRow(
            rank=offset + i + 1,
            username=p.username,
            photo_url=photo_url(p),
            city=p.city,
            level=level_info(int(lifetime))[0],
            points=int(score),
            is_me=p.user_id == me,
        )  # fmt: skip
        for i, (score, p, lifetime) in enumerate(rows)
    ]


async def my_rank(
    session: AsyncSession, user_id: uuid.UUID, scope: str, period: str, now: datetime,
    city: str | None = None,
) -> MeRank:  # fmt: skip
    """Where I stand, counted even if I have opted out (the same order the board uses)."""
    start, end = window(period, now)
    mine = (
        await session.execute(
            select(func.sum(PointEntry.points), func.max(PointEntry.earned_at)).where(
                PointEntry.user_id == user_id, _in_scope(scope), *_in_window(start, end)
            )
        )
    ).one()
    score, reached = int(mine[0] or 0), mine[1]
    if score <= 0:
        return MeRank(rank=None, points=max(score, 0))
    s = _scores(scope, start, end, city).subquery()
    better = await session.scalar(
        select(func.count()).where(
            or_(
                s.c.score > score,
                and_(s.c.score == score, s.c.reached < reached),
                and_(s.c.score == score, s.c.reached == reached, s.c.user_id < user_id),
            )
        )
    )
    return MeRank(rank=int(better or 0) + 1, points=score)


async def leaderboard(
    session: AsyncSession, scope: Scope, period: Period, city: str | None,
    viewer: uuid.UUID | None, now: datetime,
) -> LeaderboardOut:  # fmt: skip
    start, end = window(period, now)
    city = city.strip() if city and city.strip() else None
    scores = _scores(scope, start, end, city)
    entries = await _page(session, scores, 0, BOARD_SIZE, viewer)
    me: MeRank | None = None
    around: list[LeaderRow] = []
    if viewer is not None:
        city_ok = city is None or (
            (
                await session.scalar(
                    select(func.lower(Profile.city)).where(Profile.user_id == viewer)
                )
            )
            == city.lower()
        )
        if city_ok:
            me = await my_rank(session, viewer, scope, period, now, city)
            if me.rank is not None:
                first = max(me.rank - 3, 0)  # two above, me, two below
                around = await _page(session, scores, first, 5, viewer)
    return LeaderboardOut(
        scope=scope, period=period, city=city, period_start=start, period_ends_at=end,
        entries=entries, me=me, around=around,
    )  # fmt: skip


# ---- my points ----


async def _account(session: AsyncSession, user_id: uuid.UUID) -> tuple[int, int, bool]:
    row = (
        await session.execute(
            select(PointsAccount.balance, PointsAccount.lifetime, PointsAccount.hidden).where(
                PointsAccount.user_id == user_id
            )
        )
    ).one_or_none()
    return (int(row[0]), int(row[1]), bool(row[2])) if row else (0, 0, False)


async def _redeemed_this_month(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> int:
    start, end = window("month", now)
    spent = await session.scalar(
        select(func.sum(PointEntry.points)).where(
            PointEntry.user_id == user_id,
            PointEntry.reason == PointReason.redeemed,
            *_in_window(start, end),
        )
    )
    return -int(spent or 0)


async def my_points(session: AsyncSession, user_id: uuid.UUID) -> MyPointsOut:
    now = clock.utcnow()
    balance, lifetime, hidden = await _account(session, user_id)
    level, nxt = level_info(lifetime)
    entries = (
        await session.scalars(
            select(PointEntry)
            .where(PointEntry.user_id == user_id)
            .order_by(PointEntry.earned_at.desc(), PointEntry.id)
            .limit(30)
        )
    ).all()
    ranks = {sc: (await my_rank(session, user_id, sc, "all", now)).rank for sc in SCOPES}
    used = await _redeemed_this_month(session, user_id, now)
    room = min(balance, MONTHLY_REDEEM_POINTS - used) // POINTS_PER_RUPEE * POINTS_PER_RUPEE
    span = (nxt.min_points - level.min_points) if nxt else 1
    return MyPointsOut(
        balance=balance, lifetime=lifetime, hidden=hidden, level=level, next_level=nxt,
        points_to_next=(nxt.min_points - lifetime) if nxt else 0,
        progress_pct=100 if nxt is None else (lifetime - level.min_points) * 100 // span,
        rank_all=ranks["all"], rank_hosts=ranks["hosts"], rank_guests=ranks["guests"],
        history=[
            HistoryItem(
                points=e.points, reason=e.reason, label=LABELS[e.reason], earned_at=e.earned_at
            )
            for e in entries
        ],
        earn_more=list(EARN_MORE),
        tiers=TIERS,
        streak=await my_streak(session, user_id, now),
        quests=await my_quests(session, user_id, now),
        quests_reset_at=window("month", now)[1] or now,
        badges=await my_badges(session, user_id),
        redeem=RedeemInfo(
            points_per_rupee=POINTS_PER_RUPEE, min_points=MIN_REDEEM,
            monthly_cap_points=MONTHLY_REDEEM_POINTS, redeemed_this_month=used,
            available=room if room >= MIN_REDEEM else 0,
        ),
    )  # fmt: skip


async def set_hidden(session: AsyncSession, user_id: uuid.UUID, hidden: bool) -> bool:
    await ensure_account(session, user_id)
    await session.execute(
        update(PointsAccount).where(PointsAccount.user_id == user_id).values(hidden=hidden)
    )
    return hidden


async def redeem(session: AsyncSession, user_id: uuid.UUID, points: int) -> RedeemOut:
    """Turn points into wallet credit (10 points = Rs 1). The conditional debit is the lock: it
    takes the row, so a second redeem from the same person waits for the first to commit and then
    sees its entry when it checks the monthly limit. Any error rolls the whole request back."""
    if points < MIN_REDEEM or points % POINTS_PER_RUPEE:
        raise ApiError(
            422, "validation_error", f"Redeem at least {MIN_REDEEM} points, in tens.",
            {"points": "Too few"},
        )  # fmt: skip
    row = (
        await session.execute(
            select(Profile.status, Profile.verification_status).where(Profile.user_id == user_id)
        )
    ).one_or_none()
    if row is None or row.status != ProfileStatus.active:
        raise ApiError(403, "forbidden", "This account cannot redeem points.")
    if row.verification_status != VerificationStatus.verified:  # fake accounts cannot cash out
        raise ApiError(
            403, "verification_required", "Verify your face first, then you can redeem points."
        )
    won = await session.execute(
        update(PointsAccount)
        .where(PointsAccount.user_id == user_id, PointsAccount.balance >= points)
        .values(balance=PointsAccount.balance - points)
    )
    if _rows(won) == 0:
        raise ApiError(409, "not_enough_points", "You do not have that many points.")
    now = clock.utcnow()
    used = await _redeemed_this_month(session, user_id, now)
    if used + points > MONTHLY_REDEEM_POINTS:
        raise ApiError(
            409, "monthly_limit",
            f"You can turn up to Rs {MONTHLY_REDEEM_PAISE // 100} of points into credit a month.",
        )  # fmt: skip
    paise = points // POINTS_PER_RUPEE * 100
    session.add(
        PointEntry(
            user_id=user_id, points=-points, reason=PointReason.redeemed, ref_id=uuid.uuid4(),
            earned_at=now, note=f"Rs {paise // 100} of credit",
        )
    )  # fmt: skip
    await session.execute(
        update(Profile)
        .where(Profile.user_id == user_id)
        .values(credit_paise=Profile.credit_paise + paise)
    )
    session.add(
        CreditEntry(
            user_id=user_id, delta_paise=paise, reason=CreditReason.points_redeemed,
            note=f"{points} points",
        )
    )  # fmt: skip
    await session.flush()
    balance, _, _ = await _account(session, user_id)
    credit = await session.scalar(select(Profile.credit_paise).where(Profile.user_id == user_id))
    return RedeemOut(
        points_spent=points, credit_added_paise=paise, balance=balance,
        credit_balance_paise=int(credit or 0),
    )  # fmt: skip


# ---- admin ----


async def _live_profile(session: AsyncSession, user_id: uuid.UUID) -> None:
    status = await session.scalar(select(Profile.status).where(Profile.user_id == user_id))
    if status is None or status == ProfileStatus.deleted:
        raise ApiError(404, "not_found", "Person not found.")


async def admin_adjust(
    session: AsyncSession, admin_id: uuid.UUID, user_id: uuid.UUID, points: int, reason: str
) -> AdminPointsOut:
    await _live_profile(session, user_id)
    balance, _, _ = await _account(session, user_id)
    if balance + points < 0:  # the table's CHECK is the backstop; this is the clear message
        raise ApiError(409, "not_enough_points", f"They only have {balance} points to take.")
    await add_entry(
        session, user_id, points, PointReason.admin_adjust, uuid.uuid4(), clock.utcnow(), reason
    )
    await write_audit(
        session, admin_id, "user.points", "user", user_id, {"points": points, "reason": reason}
    )
    return await admin_view(session, user_id)


async def admin_revoke(
    session: AsyncSession, admin_id: uuid.UUID, entry_id: uuid.UUID, reason: str
) -> AdminPointsOut:
    """Take back one earned entry (fraud, a mistake). The entry stays, so the job never re-awards
    it; a second entry that cancels it is added. Once only."""
    entry = await session.get(PointEntry, entry_id)
    if entry is None:
        raise ApiError(404, "not_found", "Entry not found.")
    if entry.points <= 0 or entry.reason in (PointReason.revoked, PointReason.redeemed):
        raise ApiError(409, "not_revocable", "Only points that were earned can be taken back.")
    done = await session.scalar(
        select(PointEntry.id).where(
            PointEntry.user_id == entry.user_id,
            PointEntry.reason == PointReason.revoked,
            PointEntry.ref_id == entry.id,
        )
    )
    if done is not None:
        raise ApiError(409, "already_revoked", "These points were already taken back.")
    balance, _, _ = await _account(session, entry.user_id)
    if balance < entry.points:
        raise ApiError(409, "not_enough_points", "They have already spent those points.")
    if not await add_entry(
        session,
        entry.user_id,
        -entry.points,
        PointReason.revoked,
        entry.id,
        entry.earned_at,
        reason,
    ):
        raise ApiError(409, "already_revoked", "These points were already taken back.")
    await write_audit(
        session, admin_id, "points.revoke", "point_entry", entry_id,
        {"user": str(entry.user_id), "points": entry.points, "reason": reason},
    )  # fmt: skip
    return await admin_view(session, entry.user_id)


async def admin_view(session: AsyncSession, user_id: uuid.UUID) -> AdminPointsOut:
    await _live_profile(session, user_id)
    balance, lifetime, _ = await _account(session, user_id)
    rows = (
        await session.scalars(
            select(PointEntry)
            .where(PointEntry.user_id == user_id)
            .order_by(PointEntry.created_at.desc(), PointEntry.id)
            .limit(100)
        )
    ).all()
    return AdminPointsOut(
        balance=balance, lifetime=lifetime,
        entries=[
            AdminPointEntry(
                id=e.id, points=e.points, reason=e.reason, label=LABELS[e.reason],
                earned_at=e.earned_at, note=e.note,
            )
            for e in rows
        ],
    )  # fmt: skip
