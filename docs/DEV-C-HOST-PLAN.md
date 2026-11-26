# dev-c plan: host side

Branch `dev-c`. Read `PLAN-SPLIT.md` first (shared contracts, rules, launch gates). This file is your working plan: what is
done, what to build next, how each piece is built and tested, and what you depend on from the other two.

**Mission:** a host lists a great party in 10 minutes and runs the night smoothly.
**You own:** the listing wizard, guest list, check-in and scanner, host cancel and strikes, the party lifecycle job, host
dashboard, share card, and reviews and reports.

## 1. Status board
| Step | What | Status |
|---|---|---|
| Base | Listing models, draft/tier/photo/submit API, admin approve, dashboard list | **done** |
| H1 | Check-in API (scan and manual) | **done** (21 tests, mutation-checked) |
| H2 | Scanner page with live camera, counter, manual fallback | **done** (verified with a fake camera feeding real QR codes) |
| H3 | Guest list, approve/reject, party control room | **done** (approve/reject call dev-b's functions; tested with stand-ins) |
| H4 | Six-step wizard, live editing with locks, photo order | **done** (27 tests; verified end to end in Chrome) |
| H6 | Host cancel, strikes, lifecycle job | **done** (cancel uses dev-b's `cancel_booking`; tested with stand-ins; failure rolls everything back) |
| H5 | Dashboard stats | **done** |
| H7 | Share link and story card | **done** |
| H8 | Reviews and reports | **done** (`has_open_report` is ready for dev-a's payout job) |

**Still waiting on the other two areas** (integration, not host work): dev-b's `approve_request`, `reject_request` and `cancel_booking`
are stubs, so the host endpoints that call them are tested with stand-ins. Once they exist, run the end-to-end checks in section 7.
Known limits: the dashboard's expected payout ignores part-refunded guest cancellations until dev-a's refund engine exists; the
sheet to review the host from the guest side belongs to dev-b's tickets screen (the API is ready: `POST /reviews`).

## 2. What exists today (verified in the code)
| Kind | Item |
|---|---|
| Endpoints | `POST/GET /host/parties`, `GET/PATCH/DELETE /host/parties/{id}`, tiers `POST/PATCH/DELETE`, photos `POST/DELETE`, `POST .../submit`, `POST /host/checkin`, `POST /host/parties/{id}/bookings/{id}/check-in`; admin `GET /admin/parties`, approve, reject |
| Rules in code | Editable only in `draft` and `rejected`; first-time host (no live or completed party) capped at 30 guests and goes to review; trusted hosts go live instantly; status changes only through `set_status`; the database refuses `sold + held > quantity` |
| Screens | `/host` (dashboard list), `/host/new` and `/host/p/:id/edit` (3 steps: Basics, Place, Tickets and photos) |
| Shared helpers | `services/access.address_for`, `services/tickets` (QR tokens), `services/pricing.quote`, `make_party`, `make_booking`, `make_user`, `freeze_time`, `lib/native.ts`, `lib/money.ts`, `lib/datetime.ts` |
| Known shortcuts to remove | `create_draft` sets `is_host = True` for anyone (replace with `Depends(require_host)` when dev-a ships it); drafts ignore the 3-strike block; the editor has no vibe tags |

## 3. Data model changes you will make
| Table | Change | Step |
|---|---|---|
| `parties` | add `declarations_accepted_at` (nullable datetime) | H4 |
| `parties` | add `cancelled_at`, `cancel_reason` (nullable) | H6 |
| `reviews` (new, `models/review.py`) | party_id, author_id, subject_id, role (`ReviewRole`), stars 1 to 5 (CHECK), text; **unique (party_id, author_id, subject_id)** | H8 |
| `reports` (new, same file) | reporter_id, party_id, subject_id, category, details, status (`ReportStatus`), urgent, admin_notes; index (party_id, status) | H8 |
Tables are created from the models at dev startup and never altered: after changing a model, delete `api/dev.db` and re-run the seed.
Anything in `models/enums.py` (for example a new report category enum) needs the other two to approve.

## 4. API you will add
| Method and path | Step | Notes |
|---|---|---|
| `GET /host/parties/{id}/guests?status=&q=` | H3 | Counts and rows; first name, photo, age range, quantity, status, request note; never phone or full name |
| `POST /host/bookings/{id}/approve`, `/reject` | H3 | Host of that party only; calls dev-b |
| `PATCH /host/parties/{id}` on `live` listings | H4 | Locked fields return 409 `field_locked` with the field list |
| `PATCH /host/parties/{id}/photos/order` | H4 | Body: ordered photo ids |
| `POST /host/parties/{id}/submit` (extended) | H4 | Body `{declarations: true}`; response `{party, warnings}` |
| `POST /host/parties/{id}/cancel` | H6 | Body `{reason}` |
| `GET /host/dashboard` | H5 | Totals and per-party rows |
| `GET /parties/{slug}/story.png` | H7 | Public, in `routers/party_share.py` |
| `POST /reviews`, `POST /reports`, `GET /host/parties/{id}/reviewable-guests` | H8 | |

## 5. Screens you will add or change
| Route | Step | Notes |
|---|---|---|
| `/host/p/:id/scan` | H2 | Full-height camera, result card, manual search |
| `/host/p/:id/guests` | H3 | Tabs: Requests, Confirmed, Checked in; 10 s polling |
| `/host/new`, `/host/p/:id/edit` | H4 | Six steps, autosave, preview |
| `/host` | H5 | Stats header above the party cards |
| `/host/p/:id` (party control room) | H3 to H6 | Read-only summary of a submitted listing with buttons: Guests, Scan, Cancel, Share |
| `/host/p/:id/review` | H8 | Rate your guests after the party |
All at 360 px first; tap targets 44 px or more; no text on top of photos; outlined pills, never filled colour badges.

## 6. Steps

### H1 Check-in API: done
Service `services/checkin.py`, router `routers/host_checkin.py`, 21 tests. Reuse is blocked by an atomic update and also by
an early status check; either alone is enough, removing both fails 10 tests. Nothing left except to point H2 at it.

### H2 Scanner page (2 days)
- [ ] `lib/native.ts`: `scanQr(elementId, onToken)` and `stopScan()` over `html5-qrcode`; the only file that knows the library, so a Capacitor plugin can replace it later.
- [ ] `features/host/pages/ScanPage.tsx` at `/host/p/:id/scan`; request the rear camera; stop the stream on unmount.
- [ ] Posting the token: pause scanning while the request is in flight; ignore the same code for 1.5 s; map API codes to cards: `200` success (name, photo, quantity, tier), `already_checked_in`, `not_confirmed`, `invalid_ticket`, `too_early`, `ended`, `party_not_live`.
- [ ] Camera denied or missing: show a clear message and the manual search (H3's list) so the night is never blocked.
- [ ] "N of M checked in" counter; vibrate on success where supported.
- Tests: vitest for the code-to-card mapping and the cooldown; manual run on a real phone. Done when a real QR checks a guest in and the denied-camera path still works.

### H3 Guest list (3 days)
- [ ] Service `services/guest_list.py` and `routers/host_guests.py`: `GET /host/parties/{id}/guests`; other host gets 404; payload built from explicit fields (walk the JSON keys in a test).
- [ ] `POST /host/bookings/{id}/approve` and `/reject` call dev-b's functions; only for `requested` bookings; other host 404.
- [ ] Page with three tabs and polling; approve and reject buttons with optimistic state and error toast; each confirmed row has a "Check in" button using the manual endpoint.
- [ ] Party control room page `/host/p/:id` linking to Guests, Scan, Share and Cancel.
- Tests: privacy, ownership, status filtering, search by first name, approve calls the contract (monkeypatch until dev-b ships). Done when a request-mode booking is approved from the page and the guest becomes `pending_payment`.

### H4 Six-step wizard (7 days)
Map the product doc's six steps onto components: **1 Basics** (title, type, start, end) · **2 Vibe** (vibe tags from `GET /vibes`, description, photos, playlist) · **3 Location** (venue type, area, address, notes) · **4 Guests and pricing** (capacity, tiers, booking mode, gender mode, minimum age) · **5 House rules** (alcohol, food, dress code, rules checklist and custom lines, cancellation policy) · **6 Confirm** (declarations, preview, submit).
- [ ] `services/party_rules.py` (pure, unit-tested first): `min_age_for(alcohol)` (none 18, BYOB 21, licensed 25), `capacity_cap(first_time)`, `locked_fields(party, has_sales)`, `late_night_warning(end_at)` (after 1 AM IST).
- [ ] Extend `validate_for_submit`: description 100 to 1000 characters; 1 to 5 vibe tags; start at least 2 h ahead; min age at least the alcohol minimum; at least 1 photo and 1 ticket type; declarations accepted. Warnings (not errors) for a late finish.
- [ ] Submit body and response change (`SubmitIn`, `SubmitOut`); regenerate web types.
- [ ] Editing live listings: `PATCH` allowed on `live`; once any booking exists, lock start and end time, location, prices, cancellation policy, alcohol and age rules, booking mode, and lowering capacity below `sold + held`; return 409 `field_locked` listing the fields. Always editable: description, photos, rules text, dress code, playlist, vibe tags.
- [ ] `PATCH /host/parties/{id}/photos/order`; photos addable and removable while live.
- [ ] Split `BasicsStep` into the six step components; step state in the URL; autosave on blur with a "Saved" indicator; the last step shows the problems list with links back to the step.
- [ ] Live preview: map the draft to dev-b's `PartyCard` props; on phones a slide-up sheet, on desktop a side column.
- [ ] Plain-language cancellation policy preview (reuse the text in `features/feed/format.ts`).
- Tests: every rule with a passing and a failing case; lock matrix with and without a booking (`make_booking`); zod schemas mirror the API (vitest). Done when a host completes all six steps on a 360 px screen, an incomplete listing shows every problem, and locked fields reject edits after a sale.

### H6 Host cancel, strikes, lifecycle (4 days)
- [ ] `POST /host/parties/{id}/cancel`: allowed from `live` and `in_review`; one transaction: for each booking in an active status call `cancel_booking(session, id, by="host")` (dev-b frees seats and asks dev-a for a full refund); `set_status(party, cancelled)`; store reason and time; notify each guest; add one strike when guests were affected (see decision 1); if anything fails the whole cancel rolls back.
- [ ] `host_blocked` 403 at three strikes on create and submit (replace the `is_host` shortcut by `require_host` when dev-a delivers it).
- [ ] `workers/party_lifecycle.py` every 60 s: `live` parties past `end_at` become `completed`; their `confirmed` and `checked_in` bookings become `completed` (a completed booking without `checked_in_at` is a no-show). Atomic updates, safe to run twice.
- Tests: five paid guests cancelled and refunded in one request (monkeypatch dev-b and dev-a stubs); exactly one strike per cancel; fourth listing blocked after three strikes; second cancel is 409; failure rolls back everything; job idempotent with a frozen clock. Done when cancelling a party with five paid guests refunds all five in a test and adds one strike.

### H5 Dashboard (2 days)
- [ ] `GET /host/dashboard`: totals (live parties, seats sold, gross, expected payout, strikes) and one row per party. Numbers come from `bookings`, never from tier counters. Expected payout per booking: kept ticket minus commission on it using the booking's stored `commission_bps`. Payout status from dev-a's `payouts` table once it exists.
- [ ] Upgrade `/host`: stats header, party cards link to the control room.
- Tests: totals equal a hand-calculated example including cancelled and part-refunded bookings; another host's data never appears.

### H7 Share link and story card (2 days)
- [ ] `GET /parties/{slug}/story.png` (Pillow, 1080x1920): title, date, area, seats left; **no address**. Bundle an open-licence TTF in `api/app/assets/fonts/` (Pillow cannot read web fonts) and note its licence in `docs/`.
- [ ] Share button (Web Share API, copy-link fallback) on the control room and the party page link.
- Tests: image size and type; 404 for unpublished listings; the party's address string never appears in the response bytes.

### H8 Reviews and reports (4 days)
- [ ] Models in section 3; `services/reviews.py`; `routers/reviews.py` and `routers/reports.py`.
- [ ] Rules: only after the party ends; guest to host needs a `checked_in` booking; host to guest needs that guest checked in; no self-review; one per (party, author, subject), enforced by the database; a review updates `rating_avg` and `rating_count` in the same transaction; a report made during the party (start to end plus 2 h) is `urgent`.
- [ ] UI: `/host/p/:id/review` lists guests who checked in with a star rating and note; a report sheet reachable from profiles, tickets and the guest list.
- Tests: duplicate rejected, early review rejected, non-attendee rejected, average over several reviews, urgent flag, an open report is visible to dev-a's payout job. Done when ratings show on profiles and a report appears in dev-a's admin list.

## 7. Dependencies and what to do while waiting
| You need | From | Until it lands | When it lands |
|---|---|---|---|
| Confirmed bookings and real QR tickets | dev-b (G1, G3) | `make_booking(...)` factory and `make_ticket_token` | Run the end-to-end check once: mock-pay, open the ticket, scan it |
| `approve_request`, `reject_request` | dev-b (G4) | Monkeypatch the stub in tests | Remove the monkeypatch; add one real approve test |
| `cancel_booking` | dev-b (G6) | Monkeypatch in tests | Run H6's five-guest test unpatched |
| `refund_booking` (via cancel) | dev-a (P5) | Part of the monkeypatch | Same |
| `send_notification` | dev-a (P7) | The stub is a no-op: safe to call | Assert notification rows exist |
| `require_host` | dev-a (P3) | Keep the shortcut | Swap it in `routers/host_parties.py`; delete the shortcut and its test |
| `PartyCard` | dev-b (design system, exists) | Use the current component | Re-check the preview after each design change |
| `Report` read by payouts | you provide | - | Tell dev-a when H8's table is merged |

## 8. Schedule
| Week | Work | Demo |
|---|---|---|
| 1 | H2, H3 | Scan a guest in and approve a request on a phone (with dev-b's tickets) |
| 2 to 3 | H4 | A full six-step listing created and submitted on a 360 px screen |
| 4 | H6, H5 | Cancel a party and watch every guest refunded; dashboard numbers correct |
| 5 | H7, H8 | Share card; ratings and reports visible end to end |
| 6 | Buffer, bug bash, review the other two areas' PRs | Launch-gate tests all green |
Merge `origin/main` into `dev-c` at the start of every day; open a PR at the end of each step.

## 9. Tests you own (launch gates)
Address hidden until confirmed (matrix test exists; extend it for every endpoint you add) · first-time cap 30 · edits locked
after sales · reused or forged QR rejected, other host cannot scan (done) · host cancel refunds everyone and adds one strike ·
three strikes block hosting · public payloads contain no private field.
Test conventions: build data with the factories; freeze the clock for anything time-based; walk response JSON keys to prove no
private data; mutation-check any safety rule (disable it and confirm a test fails).

## 10. Risks
| Risk | Mitigation |
|---|---|
| Waiting on dev-a or dev-b | Everything is coded against fixed signatures and tested with monkeypatched stubs; integrate once each lands |
| Wizard rewrite is the largest piece | Backend rules and tests first, then split the UI one step at a time; the current 3-step editor keeps working until the six-step one replaces it |
| Camera scanning differs across phones | Test on a real cheap Android and an iPhone early (week 1); manual check-in is the fallback |
| Live-edit locks have many edge cases | One pure `locked_fields` function with a table-driven test |
| Cancelling a big party in one request | Cap is 150 guests; one transaction; test with 50 |
| Model changes break teammates' local DBs | Announce in the group chat; remind everyone to delete `dev.db` and re-seed |

## 11. Decisions to confirm (defaults in bold)
1. Does a host get a strike when they cancel a party that has no guests yet? **No: only when guests were affected.**
2. May a host cancel a party that has already started? **No; after `start_at` the party can only be completed.**
3. Do rejected or in-review listings count toward "first-time host"? **No, only live and completed ones count.**
4. Report categories: **harassment, safety, fake listing, no-show, other** (needs the other two to approve the enum).

## 12. Definition of done (every step)
Endpoint plus tests plus screen at 360 px; no private field in any response (a test walks the JSON keys); `npm run gen:api`
run; `ruff`, `mypy`, `pytest`, `eslint`, `tsc`, `vitest` and the build all pass; one commit per step with a clear message; PR
reviewed by someone else.
