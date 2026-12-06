# Money flow

How a rupee moves through Project Party, in plain words, and what to switch on to go live with Razorpay. Code: `api/app/services/{payments,refunds,payouts,payout_transfer,ledger,admin_finance}.py`, `api/app/adapters/{payments,payouts}.py`, `api/app/workers/transfers.py`. Money is integer paise everywhere and is computed only on the server.

## The short version

1. A guest pays. All guest money lands in **one platform account** (the Razorpay account). Nothing goes to a host at booking time.
2. We hold it (**escrow**) until the party has ended and the hold has passed.
3. The host's share (ticket money minus our commission) is **released**, then **sent** to the host's UPI id, automatically or by hand.
4. We keep the guest's service fee and our commission as revenue.

## Step by step

**Collection.** The guest pays ticket + platform fee through Razorpay Checkout. Only the signed `payment.captured` webhook confirms a payment (never the browser). Each payment is a row in `payments`. A discount we fund (admin promo codes, wallet credit) is not collected from anyone: it is added to the host's payout from our own pocket ("platform-funded top-up").

**Escrow.** Captured money sits in the `escrow` ledger account. Nothing is paid before the party ends.

**Release rules** (`services/payouts.py`, unchanged): an ended party's payout is released `end + 24 h` for a trusted host, `end + 72 h` for a new host, unless

- an open report or an open chargeback holds it (`paused`),
- fewer than half the sold seats were checked in at the door (`held`: an admin decides),
- the host is suspended, or changed their payout handle in the last 7 days.

**Commission.** Taken per booking at the rate it was booked with (`bookings.commission_bps`), half-up in paise. The platform fee is the guest's service fee on top of the ticket and is never the host's.

**Revenue** (service fees + commission, plus any platform fee we kept after a guest cancelled) is recognised at the moment a payout is released. It is stored on the payout (`revenue_paise`) so it never moves afterwards.

**TDS under section 194-O.** Setting `tds_bps` (default 0, in Admin > Finance > Payout settings, max 20%). When above zero, that share of the host's payout is withheld, fixed when the payout is released (`payouts.tds_paise`, half-up in paise). The host is sent `amount - TDS`; the withheld part is the `tds_withheld` ledger account and is shown on the host's payout list and earnings statement. **We must pay the TDS to the government and file the return ourselves; the app records it but does not do that.** The rate is the owner's accountant's call.

**GST on our fees.** Our service fee and commission are our income and attract 18% GST once the business is GST-registered. The ledger records revenue as the amount charged (treated as GST-inclusive); it does not split out the GST. Until a GSTIN is set (`INVOICE_GSTIN`) receipts are payment receipts, not tax invoices. Decide with your accountant before launch whether the fees shown to people are inclusive or exclusive of GST; the split is a reporting job on top of `platform_revenue`.

**Refunds.** Guest cancels: a share of the ticket by policy and notice (flexible/moderate/strict), the platform fee is never refunded. Host cancels, or an admin refunds: everything. Refunds go back through Razorpay, one per (booking, reason), idempotent. A refund leaves escrow.

**Chargebacks.** A bank dispute arrives on the signed webhook (or an admin logs it). While open, the party's payout is paused. If lost, the host is not paid for that booking, the amount leaves escrow (`chargebacks_out`). Clawing back a payout already sent for a chargeback lost later is a manual step (escrow goes negative, and Finance shows it).

**Ledger and reconciliation.** `ledger_entries` is append-only, double-entry-lite: every event is a set of signed lines that add up to zero, with a database unique key on `(source_type, source_id, line)` so posting twice is impossible. Nothing in the payment, refund or payout code writes to it: `ledger.post_missing` scans captured payments, processed refunds, lost chargebacks, released and paid payouts and posts what is missing (worker job every minute, and before the Finance numbers are read). Accounts: `gateway_in`, `escrow`, `host_payable`, `platform_revenue`, `platform_promo`, `refunds_out`, `chargebacks_out`, `gateway_out`, `tds_withheld`.

`reconcile` compares the ledger with the source tables:

    collected + promo funded - refunded - chargebacks - paid out - revenue - withheld
        == escrow + host_payable   (what we hold for hosts)

It returns the difference; 0 means every rupee is explained. A non-zero number in Admin > Finance means a bug or a refund after payout: do not send more money until it is understood. Payouts released before the ledger existed carry `revenue_paise = 0`.

## Paying hosts

Status machine: `held / paused -> released -> processing -> paid | failed`.

- **Manual (default)**: Admin > Payouts: download the CSV (host, UPI id, amount minus TDS), send the money from your bank, record each bank reference with "Mark paid". A `failed` payout can be paid by hand too. This is always the fallback.
- **Automatic** (`payout_mode = auto`, Admin > Finance): the worker (`workers/transfers.py`, every 60 s) sends released payouts through the `PayoutGateway` adapter. For each payout: (1) one conditional `UPDATE released -> processing` claims it (two workers can never both send); (2) the network call goes out with the payout id as idempotency key; (3) it is marked `paid` with the bank reference (host gets the "payout paid" notification) or `failed`.
  - A crash between send and mark leaves it `processing`; after the 15-minute lease the worker looks again with the same key (or asks the gateway for the status), so the host is paid once.
  - Failed: retried with backoff 5 min, 15 min, 1 h, 4 h; after 5 attempts it stays `failed` for an admin (Admin > Finance > Retry with a reason, or pay by hand). Each new attempt after a refusal gets its own key (`<payout id>:<n>`) because a gateway repeats its refusal for a repeated key.
  - `auto_payout_max_paise` (default Rs 20,000): a bigger payout is not sent until an admin approves it (`POST /admin/payouts/{id}/approve`, audited).
  - The existing safety rules still apply at send time: host has a payout handle, not changed in the last 7 days, not suspended. A payout an admin already marked paid is `paid`, so it can never be claimed. A payout being sent cannot be marked paid by hand.
  - Switching back to manual stops new sends but still settles payouts already in flight.

## Choosing the gateway (`PAYOUT_PROVIDER`)

| Value | What it is | Holds the money |
|---|---|---|
| `mock` | dev and tests only; refused outside dev | nobody |
| `razorpayx` | RazorpayX Payouts: we hold money in our own current account and send UPI payouts | **us** |
| `route` | Razorpay Route: Razorpay holds the host's share and settles to the host's linked account | **Razorpay** |

**Legal note for the owner.** In India, holding other people's money and paying it onward is "payment aggregation" and needs an RBI authorisation. The safe production design is a licensed gateway's marketplace product (Razorpay Route) so we never hold funds. RazorpayX pays out from money in *our* account, which is the part to check. Confirm with Razorpay which of RazorpayX or Route fits an events marketplace that collects guest money and pays hosts later, and take your accountant's and lawyer's advice before turning on `auto`.

## Go-live with Razorpay

**Products to enable in the Razorpay dashboard**

1. **Payments** (Checkout, refunds, disputes): already used for collection.
2. Then ONE of: **RazorpayX** (a current account with a UPI payouts balance; note its account number) **or** **Route** (marketplace; needs Razorpay's approval).

**Test mode first.** Use test keys (`rzp_test_...`) everywhere. RazorpayX test mode has a test account number; payouts to a test VPA succeed or fail on fixed amounts per Razorpay's docs. Walk through: book and pay a party, end it, wait out (or in dev shorten) the hold, set mode to Automatic with a low ceiling, confirm a payout goes `released -> processing -> paid` and the host got the notification, then check Admin > Finance reconciles to 0. Break it on purpose (bad UPI id): the payout must show `failed` with the reason and a Retry button.

**Webhooks.** One URL for everything: `https://<your-api-domain>/api/v1/webhooks/payments`, with the secret equal to `PAYMENT_WEBHOOK_SECRET` (32+ chars). Subscribe to:

- `payment.captured`, `payment.failed`, `refund.processed`
- `payment.dispute.created`, `payment.dispute.under_review`, `payment.dispute.action_required`, `payment.dispute.won`, `payment.dispute.lost`, `payment.dispute.closed`
- `payout.processed`, `payout.failed`, `payout.reversed` (RazorpayX webhooks are set up in the RazorpayX dashboard under Developer Controls; use the same URL and secret)

Events are verified by HMAC signature and recorded once in `webhook_events`; a replay changes nothing. A missed payout webhook is covered by the worker: a payout still `processing` after 15 minutes is polled (`GET /v1/payouts/{id}`).

**Environment** (see `deploy/env.production.example`; never commit real values)

    PAYMENT_PROVIDER=razorpay
    RAZORPAY_KEY_ID=rzp_live_xxxxxxxx
    RAZORPAY_KEY_SECRET=...                # from the dashboard, kept in the server env only
    PAYMENT_WEBHOOK_SECRET=...             # 32+ random characters, same value in the dashboard
    PAYOUT_PROVIDER=razorpayx              # or route
    RAZORPAYX_ACCOUNT_NUMBER=2323230012345678   # RazorpayX only
    PAYOUT_MODE=manual                     # default before the admin changes it in Finance

Outside dev the app refuses to start with `PAYOUT_PROVIDER=mock` and automatic mode, or with `razorpayx` and no account number. The admin's choice (Automatic / By hand, ceiling, TDS) is stored in the database and overrides the env defaults.

**RazorpayX details.** The first payout for a host creates a Razorpay contact and a `vpa` fund account from their UPI id (saved on `host_accounts` and reused; a new UPI id creates a new fund account). `POST /v1/payouts`: `mode=UPI`, `purpose=payout`, `reference_id` = our payout id, header `X-Payout-Idempotency` = our key, `queue_if_low_balance=true` (a payout waits if the account is low, then settles; top up the RazorpayX balance before turning on `auto`). Statuses `queued/pending/processing/scheduled` keep our payout `processing`; `processed` marks it paid with the UTR; `failed/reversed/cancelled/rejected` fail it.

**Route details and onboarding (not switched on).** The adapter creates one transfer per guest payment (`POST /v1/payments/{id}/transfers`, the host's share taken from the party's payments oldest first) and can create them `on_hold` with `on_hold_until` and release them later (`PATCH /v1/transfers/{id}` `on_hold=false`). What is still needed before Route can be used:

1. Razorpay approves Route on the account.
2. Each host becomes a Razorpay **linked account** (v2 accounts API: legal name, PAN, bank account, KYC). This is a host onboarding flow that does not exist yet; until it does, an admin can save a host's `acc_...` id in `host_accounts.payout_fund_account_id`.
3. Decide whether to move money at capture time (`on_hold` until the party passes, so Razorpay holds it; this needs the transfer created in the payment path) or at release time (what the worker does today).
4. Test with Razorpay test keys, including a failed transfer and a reversal.

**If something fails.** Gateway refusal or timeout: `failed`, retried with backoff, then Admin > Finance > Failed payouts (Retry with a reason, or pay by hand). Gateway says `reversed` after we marked it paid: the payout stays `paid` with a note on it; check the bank by hand (the ledger is append-only: add a correcting entry if money really came back). Mismatch in Finance: stop sending, compare `payments`, `refunds`, `payouts` rows with the Razorpay dashboard.

**Ops checklist.** Keep a day's RazorpayX balance above the expected payouts. Pay the TDS to the government by the due date and keep the challan. The audit log records every admin approve, retry, mark-paid and settings change; automatic sends have no admin, so the payout row itself (`paid_at`, `payment_reference`, `attempts`) is the record.
