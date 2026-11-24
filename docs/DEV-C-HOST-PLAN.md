# dev-c plan: host side

Branch `dev-c`. Read `PLAN-SPLIT.md` first (contracts, rules, schedule). Mission: **a host lists a great party in 10 minutes
and runs the night smoothly.** You own everything a host touches: the listing wizard, guest list, check-in, cancelling,
share card, host stats, and reviews and reports.

Already built for you: listing models, draft/tier/photo/submit endpoints, 3-step editor, `set_status`, `address_for`,
admin approve. Ticket tokens (`services/tickets.py`) and the `Booking` model exist; until dev-b's booking code lands, create
bookings in tests with `make_booking(party, guest, status=...)`.

Files you own: `routers/host_*.py`, `routers/reviews.py`, `routers/reports.py`, `routers/party_share.py`, `services/parties.py`,
`services/party_rules.py`, `services/access.py`, `services/reviews.py`, `models/party.py`, `models/review.py`,
`workers/party_lifecycle.py`, `web/src/features/host/`, `web/src/features/reviews/`.

Contracts you consume: `approve_request`, `reject_request`, `cancel_booking` (dev-b); `send_notification`,
`require_host`, `quote` (dev-a). Contracts you provide: `address_for`, `set_status`, `Review` and `Report` tables.

## Sprint 1: run the night (needs dev-b's confirmed bookings only for the final demo)

### H1 Check-in API
| | |
|---|---|
| Build | `routers/host_checkin.py`: `POST /host/checkin {token}` and `POST /host/parties/{id}/bookings/{booking_id}/check-in` (manual, same code path). `services/checkin.py` with one function `check_in(session, host_id, booking_id)` |
| Rules | Parse the token with `parse_ticket_token`; invalid or forged -> 400 `invalid_ticket`. A ticket for another host's party -> **404** (reveal nothing). Party must be `live`. Allowed from 2 h before `start_at` to `end_at` (`too_early`, `ended`). Booking `checked_in` -> 409 `already_checked_in` (include guest first name and `checked_in_at`); any status other than `confirmed` -> 409 `not_confirmed` |
| The atomic step | `UPDATE bookings SET status='checked_in', checked_in_at=:now WHERE id=:id AND status='confirmed'`; zero rows means someone else got there first, so return `already_checked_in`. Never read-then-write |
| Response | Guest first name, photo, quantity, tier name, so the host can look at the person |
| Tests | Reused token rejected; two parallel scans of one ticket give exactly one success; forged token; token of another host's party gives 404; outside the window (frozen clock); non-confirmed statuses; manual path behaves identically |
| Done when | A second scan of the same QR fails and the first succeeds, even when sent at the same instant |

### H2 Scanner page `/host/p/:id/scan`
| | |
|---|---|
| Build | `features/host/pages/ScanPage.tsx`; add `scanQr(elementId, onToken)` and `stopScan()` to `lib/native.ts` using `html5-qrcode` (the file is the single place to swap in a Capacitor plugin later); manual search box (by guest first name) using `GET /host/parties/{id}/guests?q=`; result card with clear success / already used / invalid states |
| Behaviour | Continuous scanning with a 1.5 s cooldown per code; vibrate on success; handle camera permission denied with a manual-entry fallback; show "N of M checked in" |
| Tests | vitest for the result-state mapping from API error codes; manual run on a real phone |
| Done when | Scanning a real ticket QR on a phone checks the guest in; denied-camera path still works |

### H3 Guest list
| | |
|---|---|
| Build | `GET /host/parties/{id}/guests?status=&q=` returning counts plus rows; `POST /host/bookings/{id}/approve` and `/reject` calling dev-b's `approve_request` / `reject_request`; page `/host/p/:id/guests` with tabs Requests / Confirmed / Checked in and 10 s polling |
| Rules | Only that party's host (other host -> 404). Rows show first name, photo, age range, quantity, status and the request note; **never phone number or full name**. Approve/reject only for `requested` bookings |
| Tests | Another host gets 404; payload has no private fields (walk the JSON keys); approve and reject call the contract (monkeypatch the stub until dev-b ships) |
| Done when | A request-mode booking can be approved from the page and the guest moves to `pending_payment` |

## Sprint 2: the full listing wizard

### H4 Six-step wizard (replaces the current 3-step editor)
Steps follow the product doc: 1 Basics, 2 Vibe, 3 Location, 4 Guests and pricing, 5 House rules, 6 Confirm.

| Part | Details |
|---|---|
| Model | Add `declarations_accepted_at` to `parties`. `services/party_rules.py` (pure, unit-tested): `min_age_for(alcohol_policy)` (none 18, BYOB 21, licensed venue 25), `capacity_cap(first_time)`, `locked_fields(party, has_sales)` |
| Validation at submit (field-level errors, extend `validate_for_submit`) | Description 100 to 1000 characters; 1 to 5 vibe tags from `GET /vibes`; start at least 2 h ahead; min age at least the alcohol minimum; at least 1 photo and 1 ticket type; declarations accepted. Return `warnings` (not errors) when the party ends after 1 AM |
| Editing live listings | `PATCH` allowed on `live`. Once any booking exists these are locked and return 409 `field_locked` with the field list: start/end time, location, ticket prices, cancellation policy, alcohol policy, min age, booking mode, and lowering capacity below `sold + held`. Always editable: description, photos, rules text, dress code, playlist, vibe tags |
| Photos | `PATCH /host/parties/{id}/photos/order`; photos can be added or removed on a live listing |
| UI | Six steps with progress bar; debounced autosave on field blur with a "saved" indicator; live preview that renders dev-b's `PartyCard` from the draft; sticky bottom action bar; the submit page lists problems with links to the step; plain-language preview of the cancellation policy |
| Tests | Each rule has a failing and a passing case; lock matrix with and without a booking (use `make_booking`); zod schemas mirror the API (vitest) |
| Done when | A host completes all six steps on a 360 px screen; incomplete listings show every problem; locked fields reject edits after a sale |

## Sprint 3: money flow from the host's side

### H6 Host cancel, strikes, lifecycle job (do this before H5)
| | |
|---|---|
| Build | `POST /host/parties/{id}/cancel {reason}`; `workers/party_lifecycle.py` |
| Cancel rules | Allowed for `live` and `in_review`. For each booking in an active status call `cancel_booking(session, id, by="host")` (dev-b frees seats and triggers a full refund through dev-a); set the party `cancelled` via `set_status`; `strikes += 1`; notify every guest with `send_notification(kind=booking_cancelled)`; at 3 strikes block create and submit with 403 `host_blocked` |
| Lifecycle job (every 60 s, idempotent, atomic updates) | `live` parties with `end_at < now` become `completed`; their `confirmed` and `checked_in` bookings become `completed` (a completed booking with no `checked_in_at` is a no-show) |
| Tests | All guests cancelled and refunded in one request (monkeypatch the dev-b / dev-a stubs until they ship); exactly one strike per cancel; fourth listing blocked after three strikes; cancelling twice is a 409; job run twice changes nothing; frozen clock |
| Done when | Cancelling a party with 5 paid guests refunds all 5 in a test and adds one strike |

### H5 Host dashboard and stats
| | |
|---|---|
| Build | `GET /host/dashboard`; upgrade `/host`: header stats (live parties, seats sold, gross, expected payout, strikes) plus the existing party cards |
| Rules | Numbers come from `bookings`, not from tier counters. Expected payout per booking: kept ticket minus commission on it, using the booking's stored `commission_bps` (same arithmetic as `quote`). Payout status shown from dev-a's `payouts` table once it exists, "not due yet" before |
| Tests | Numbers match a set of factory bookings including cancelled and partially refunded ones; another host's data never appears |
| Done when | Dashboard totals equal a hand-calculated example |

## Sprint 4

### H7 Share link and story card
`GET /parties/{slug}/story.png` in `routers/party_share.py` (public; the card contains title, date, area and seats left, never the address). Draw with Pillow at 1080x1920 using a bundled open-licence TTF in `api/app/assets/fonts/` (Pillow cannot read the web fonts). Share button on the party page and host dashboard using the Web Share API, falling back to copy-link. Tests: image size, no address text in the pixels' source data, 404 for unpublished listings.

### H8 Reviews and reports
| | |
|---|---|
| Models | `Review` (party, author, subject, role `guest_to_host` / `host_to_guest`, stars 1 to 5, text; **unique (party, author, subject)**), `Report` (reporter, party, subject, category, details, status `open/resolved/dismissed`, `urgent`, admin notes) |
| Rules | Only after the party ends. Guest-to-host needs a `checked_in` booking; host-to-guest needs that guest checked in; no self-review. A review updates `rating_avg` and `rating_count` in the same transaction. A report made while the party is live (start to end plus 2 h) is `urgent`. An open report pauses the payout (dev-a reads your table) |
| Endpoints / UI | `POST /reviews`, `POST /reports`, `GET /host/parties/{id}/reviewable-guests`; rating sheet after the party; report sheet reachable from profiles, tickets and the guest list |
| Tests | Duplicate review rejected; before the party rejected; non-attendee rejected; rating average correct over several reviews; urgent flag |
| Done when | Ratings appear on profile pages and a report shows up in dev-a's admin list |

## Your launch-gate tests
Address hidden until confirmed (matrix test exists, extend it for your endpoints); first-time cap; edits locked after sales;
reused or forged QR rejected; another host cannot scan; host cancel refunds everyone and adds one strike; three strikes block hosting.

## Definition of done for every step
Endpoint plus tests plus screen at 360 px; no private field in any response (walk the JSON keys in a test); `npm run gen:api`
run; `ruff`, `mypy`, `pytest`, `eslint`, `tsc`, `vitest` and the build all pass; PR reviewed by someone else.
