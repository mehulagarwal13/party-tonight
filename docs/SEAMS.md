# Contracts between areas

The full table (owner, caller, rules) is in `PLAN-SPLIT.md` section 2. This file is the short index of where each contract lives.
Append new rows; never rewrite another owner's.

| Contract | File | Owner | Status |
|---|---|---|---|
| `create_booking`, `approve_request`, `reject_request`, `confirm_booking`, `cancel_booking` | `api/app/services/bookings.py` | dev-b | **built** |
| `start_payment`, `PaymentOrder` | `api/app/services/payments.py` | dev-a | **built** |
| `refund_booking`, `refund_all_for_party`, `refund_preview(session, booking_id, actor)` | `api/app/services/refunds.py` | dev-a | **built** |
| `send_notification` | `api/app/services/notifications.py` | dev-a | **built** |
| `require_verified`, `require_host` | `api/app/services/verification.py` | dev-a | **built** |
| `age_gate` | `api/app/services/verification.py` | dev-a | **built** |
| `quote` | `api/app/services/pricing.py` | dev-a | **built** |
| `address_for` | `api/app/services/access.py` | dev-c | **built** |
| `make_ticket_token`, `parse_ticket_token` | `api/app/services/tickets.py` | dev-b | **built** |
| `set_status` (party transitions) | `api/app/services/parties.py` | dev-c | **built** |
| `Booking`, `Waitlist` models | `api/app/models/booking.py` | dev-b | **built** |
| `Review`, `Report` models | `api/app/models/review.py` | dev-c | **built** |
