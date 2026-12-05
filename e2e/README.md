# End-to-end checks (real Chrome)

These drive the real app the way a person would. Run them before every deploy, against a **fresh seeded dev database**.

```bash
# terminal 1: API (from api/)   ENVIRONMENT=dev FACE_BACKEND=fake .venv/bin/uvicorn app.main:app --port 8000 > api.log 2>&1
#   (FACE_BACKEND=fake: Chrome's fake camera has no face, so the always-pass engine stands in)
#   database: rm -f dev.db* && .venv/bin/python -m app.scripts.seed
# terminal 2: web (from web/)   npm run dev
cd e2e && npm install
API_LOG=../api/api.log npm run all
```

- `guest-journey`: sign up (terms box), confirm the email link (read from the API log), profile picture, the live face check with a fake camera, phone code, guest books, reloads mid-payment, pays, gets the QR ticket.
- `platform-checks`: forgot/reset password by emailed link (the dev email goes to the API log), a seeded host's dashboard, guest list and scanner, every admin tab.

Each ID number can verify one account, so the guest journey makes up a fresh one on every run.
