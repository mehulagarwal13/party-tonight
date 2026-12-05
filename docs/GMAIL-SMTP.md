# Sending email through Gmail

Project Party sends its emails (confirm your email, booking and payout notices, password reset)
through any SMTP server. Gmail works and costs nothing. Setup takes about five minutes.

## 1. Make an app password
Use a Gmail address made for the product (for example `projectparty.app@gmail.com`), not a
personal one. Google does not allow your normal password for apps.

1. Open https://myaccount.google.com/security and turn on **2-Step Verification**.
2. Open https://myaccount.google.com/apppasswords, name it "Project Party", and click Create.
3. Copy the 16 letters Google shows (spaces do not matter). You will not see them again.

## 2. Put it in the env file
In `api/.env` for development, or `/etc/project-party/api.env` on the server:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=projectparty.app@gmail.com
SMTP_PASSWORD=abcd efgh ijkl mnop
EMAIL_FROM="Project Party <projectparty.app@gmail.com>"
```
`EMAIL_FROM` must be the same Gmail address: Gmail replaces any other sender. Port 587 uses
STARTTLS (the default). Port 465 also works and is encrypted from the start; leave
`SMTP_TLS=true`.

## 3. Check it
```
cd api && .venv/bin/python -m app.scripts.send_test_email you@gmail.com
```
It prints what it used (never the password) and either "sent" or the reason it failed, in plain
words. The first message can land in spam: mark it "not spam" once.

## 4. How people are asked to confirm
Signing up queues a "Confirm your email" message with a link that works for 24 hours. The
Verify page shows a Resend button (5 a day). **Booking and hosting need a confirmed email**, so
a wrong or mistyped address is caught before anyone can book. Switch this off only for tests with
`REQUIRE_EMAIL_VERIFICATION=false`.

If Gmail is down or the password is wrong, nothing is lost: emails wait in the outbox and are
retried with growing gaps (6 tries), and go out as soon as the settings are fixed.

## Limits to know
- A normal Gmail account may send about **500 emails a day** (Google Workspace about 2,000).
  That is plenty for confirmation and booking emails at first. When you outgrow it, change only
  these five settings to another provider's SMTP details; nothing else in the code changes.
- Gmail may pause an account that suddenly sends a lot. Keep one address for this and do not
  use it for newsletters.
- Mail from a Gmail address to Gmail users arrives reliably. To other providers it usually does
  too, because Google signs it. A custom domain with its own SPF and DKIM is better long term.
