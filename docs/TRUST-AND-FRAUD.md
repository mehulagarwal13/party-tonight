# Trust and fraud controls

What stops fake parties, fake people and stolen money, and where each rule lives. Every rule has a test (`api/tests/test_fraud_controls.py`, `test_id_verification.py`, `test_money_loopholes.py`).

## The scam this is built against
A host lists a party that will never happen, guests pay, the host cashes out. Defence is layered: make the listing hard to publish, make the money hard to take, and make it cheap to undo.

| Layer | Rule | Code |
|---|---|---|
| One person, one account | The face signature of a verified person is compared with every other verified account when someone verifies; a face that matches another account, or one belonging to a suspended account, goes to an admin instead of passing. Signatures are kept only for verified people and erased on rejection and on account deletion. | `services/face_verify.py` |
| Who | A live face check against the profile picture (3 camera photos, head turns), plus a confirmed email and phone. Doubtful matches and faces that look like another account are seen by an admin (each look audited); photos are deleted at once. | `services/face_verify.py`, `services/verification.py`, `routers/admin_verifications.py` |
| Who | Phone confirmed by one-time code; a number belongs to one account. | `services/phone.py` |
| Listing | A new host: every listing reviewed, capacity 30, **one party in the pipeline at a time**, edits to an approved listing go back to review while nobody has booked. | `services/parties.py` |
| Listing | Trust is earned: 2 completed parties, each with 3 different **paying** guests checked in at the door, no open or upheld report. A party never counts toward its own payout delay. Free tickets, the host's own booking, listing or going live never earn it. | `services/host_trust.py` |
| Money | Payout needs **at least half of the sold seats checked in**; otherwise it stays `held` for an admin (who sees the numbers). | `services/payouts.py` |
| Money | New hosts wait 72 h, trusted hosts 24 h. An open report pauses the payout. A suspended host is not paid. Changing the payout UPI pauses payouts 7 days. | `services/payouts.py`, `services/host_trust.py` |
| Signals | Only the host or a guest with a paid booking can report a party. Two different paying guests calling a coming party fake pull it off sale; if nobody reviews it before the start, it is cancelled and everyone refunded. | `services/reviews.py`, `workers/party_lifecycle.py` |
| Undo | Admin take-down (cancel, full refund, strike), refund-all for a party that never happened, release of a held payout. Suspending a host cancels and refunds their coming parties. | `services/admin_ops.py` |
| Review | The reviewer sees the whole listing, whether the host is new, strikes, and whether it was pulled back; the identity queue flags reused or banned IDs. | `routers/admin*.py`, web admin |

## What the free version cannot do
- It cannot prove an ID is genuine. The selfie-with-code and the admin's eyes are the check. A paid identity service (DigiLocker, a KYC provider) plugs in where `decide` is called, and the payout-account name check needs a bank-verification service. Do both before real money moves at scale.
- Check-in is scanned by the host, so a host could check in friends. Controls: the host's own bookings never count, trust needs 3 *different* guests twice, new hosts are capped at 30 seats and one party, payouts wait, reports freeze money.

## Tuning knobs (one place each)
`host_trust.py`: `MIN_GUESTS`, `PARTIES_TO_TRUST`, `PAYOUT_DELAY_NEW`, `PAYOUT_DELAY_TRUSTED`, `PAYOUT_HANDLE_COOLDOWN`. `reviews.py`: `FAKE_REPORTS_TO_PULL`. `party_rules.py`: `FIRST_TIME_CAP`.
