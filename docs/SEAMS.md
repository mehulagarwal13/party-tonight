# Seams owned by Dev C

Stubs are in `api/app/services/`. Signatures are the contract; the bodies get real in the step shown.
Change a signature only with all three devs agreeing (open an issue).

| Function | Who calls it | Signature | Real in |
|---|---|---|---|
| `require_verified` (dependency) | Dev B booking endpoints, Dev A host onboarding | `Depends(require_verified)` returns `CurrentUser` | C10 |
| `refund_booking` | Dev B guest cancel, Dev A host cancel (per booking) | `await refund_booking(session, booking_id, reason) -> RefundResult` | C16 |
| `send_notification` | Dev A and Dev B, after a state change | `await send_notification(session, user_id, kind, data)` | C21 |

Rules: all three run inside the caller's transaction and the caller commits. `refund_booking` is idempotent per
`(booking_id, reason)`. A `refund_all_for_party(session, party_id)` for host cancel is added in C16.

## Needed from the others
| From | What | Needed by |
|---|---|---|
| Dev A | Function to change a party's status (admin review queue) | Sprint 2 |
| Dev B | `bookings` table, status enum, `confirm_booking()`, `hold_seats()` | Sprint 2 end |
