"""Shared status enums. Changing a value here affects all three devs: get all three to approve."""

from enum import StrEnum


class Role(StrEnum):
    user = "user"
    admin = "admin"


class ProfileStatus(StrEnum):
    active = "active"
    suspended = "suspended"
    deleted = "deleted"  # the person asked us to erase their account


class VerificationStatus(StrEnum):
    none = "none"
    pending = "pending"
    verified = "verified"
    rejected = "rejected"


class PartyStatus(StrEnum):
    draft = "draft"
    in_review = "in_review"
    live = "live"
    rejected = "rejected"
    cancelled = "cancelled"
    completed = "completed"  # "sold out" is derived from seats left, never stored


class PartyType(StrEnum):
    house_party = "house_party"
    rooftop = "rooftop"
    game_night = "game_night"
    dinner = "dinner"
    music_jam = "music_jam"
    dance = "dance"
    other = "other"


class VenueType(StrEnum):
    own_home = "own_home"
    rented_home = "rented_home"
    terrace = "terrace"
    cafe_licensed = "cafe_licensed"
    farmhouse = "farmhouse"


class BookingMode(StrEnum):
    instant = "instant"
    request = "request"


class GenderMode(StrEnum):
    off = "off"
    show_ratio = "show_ratio"
    cap_per_gender = "cap_per_gender"


class AlcoholPolicy(StrEnum):
    none = "none"
    byob = "byob"
    served = "served"
    licensed_venue = "licensed_venue"


class FoodOption(StrEnum):
    none = "none"
    snacks = "snacks"
    dinner = "dinner"


class DisputeStatus(StrEnum):
    open = "open"  # the cardholder's bank is asking; the party's money is held
    won = "won"
    lost = "lost"
    closed = "closed"  # settled some other way


class SupportStatus(StrEnum):
    open = "open"  # waiting for us
    answered = "answered"  # waiting for the person
    closed = "closed"


class SupportCategory(StrEnum):
    booking = "booking"
    payment = "payment"
    safety = "safety"
    account = "account"
    other = "other"


class PromoKind(StrEnum):
    percent = "percent"  # value is 1-100
    flat = "flat"  # value is paise off the whole booking


class CreditReason(StrEnum):
    referral_reward = "referral_reward"
    spent = "spent"
    restored = "restored"
    admin_grant = "admin_grant"
    points_redeemed = "points_redeemed"


class CancellationPolicy(StrEnum):
    flexible = "flexible"
    moderate = "moderate"
    strict = "strict"


class BookingStatus(StrEnum):
    requested = "requested"  # request-to-join, before the host decides
    pending_payment = "pending_payment"
    confirmed = "confirmed"
    checked_in = "checked_in"
    completed = "completed"
    expired = "expired"
    rejected = "rejected"
    cancelled_by_guest = "cancelled_by_guest"
    cancelled_by_host = "cancelled_by_host"
    refunded = "refunded"


class WaitlistStatus(StrEnum):
    waiting = "waiting"
    offered = "offered"
    expired = "expired"
    converted = "converted"


class PaymentStatus(StrEnum):
    created = "created"
    captured = "captured"
    failed = "failed"
    partially_refunded = "partially_refunded"
    refunded = "refunded"


class RefundReason(StrEnum):
    guest_cancel = "guest_cancel"
    host_cancel = "host_cancel"
    admin = "admin"
    duplicate = "duplicate"  # a second charge for an already-paid booking


class RefundStatus(StrEnum):
    pending = "pending"
    processed = "processed"
    failed = "failed"


class PayoutStatus(StrEnum):
    held = "held"
    paused = "paused"
    released = "released"  # approved: due to be transferred
    processing = "processing"  # claimed by the transfer job: being sent to the host's UPI id
    paid = "paid"  # transferred, with the bank reference recorded
    failed = "failed"  # the transfer was refused: retried automatically, then waits for an admin


class EmailStatus(StrEnum):
    pending = "pending"
    sent = "sent"
    failed = "failed"  # gave up after the last retry


class PushStatus(StrEnum):
    pending = "pending"
    sent = "sent"
    failed = "failed"


class ReviewRole(StrEnum):
    guest_to_host = "guest_to_host"
    host_to_guest = "host_to_guest"


class ReportStatus(StrEnum):
    open = "open"
    resolved = "resolved"
    dismissed = "dismissed"


class ReportCategory(StrEnum):
    harassment = "harassment"
    safety = "safety"
    fake_listing = "fake_listing"
    no_show = "no_show"
    other = "other"


class NotificationKind(StrEnum):
    booking_confirmed = "booking_confirmed"
    booking_request = "booking_request"
    request_approved = "request_approved"
    request_rejected = "request_rejected"
    booking_cancelled = "booking_cancelled"
    party_reminder = "party_reminder"
    rating_request = "rating_request"
    listing_approved = "listing_approved"
    listing_rejected = "listing_rejected"
    waitlist_offer = "waitlist_offer"
    payout_paid = "payout_paid"
    new_message = "new_message"
    saved_filling = "saved_filling"
    credit_earned = "credit_earned"
    new_announcement = "new_announcement"
    followed_host_party = "followed_host_party"
    ticket_transferred = "ticket_transferred"
    support_reply = "support_reply"
    co_host_invited = "co_host_invited"
    season_prize = "season_prize"
    superhost_earned = "superhost_earned"
    superhost_lost = "superhost_lost"
