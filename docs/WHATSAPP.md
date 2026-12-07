# WhatsApp alerts

People who switch on **WhatsApp alerts** (Profile → edit, needs a confirmed phone) get three
messages: their ticket, a reminder about two hours before the party, and a waitlist seat that
opened up. Nothing else is ever sent on WhatsApp. Until it is set up, `WHATSAPP_BACKEND=off`
hides the switch; in development `fake` writes the messages to the API log instead of sending.

## Set it up (once)

1. Create a Meta Business account and add **WhatsApp** to an app at developers.facebook.com.
   Add a phone number that is not already on a WhatsApp app, and verify the business.
2. In WhatsApp Manager → Message templates, create these three, category **Utility**, language
   English (`en`). Names and the order of the `{{n}}` values must match exactly:

   | Name | Text |
   |---|---|
   | `pp_ticket` | You're going to {{1}}! Your ticket and QR code are here: {{2}} |
   | `pp_starts_soon` | {{1}} starts at {{2}}. Have your ticket ready at the door: {{3}} |
   | `pp_waitlist_seat` | A seat at {{1}} just opened up for you. It is held for 30 minutes: {{2}} |

   Approval usually takes minutes to a day. Templates approved in another language: set
   `WHATSAPP_LANGUAGE` to that code (one language for all three).
3. Create a **permanent** access token (System user in Business settings, with
   `whatsapp_business_messaging`), and copy the **Phone number ID** (not the phone number).
4. In `.env`: `WHATSAPP_BACKEND=meta`, `WHATSAPP_TOKEN=...`, `WHATSAPP_PHONE_NUMBER_ID=...`, then
   restart the API and the worker.

## How it behaves

- Messages are queued with the event and sent by the worker (`whatsapp` jobs in admin Health),
  never twice for the same thing. Network errors, rate limits and Meta's 5xx are retried with
  backoff (5 tries); a refusal (wrong template, number not on WhatsApp) is not.
- The phone number is read when sending, so switching alerts off or changing the number stops
  anything still queued. Deleting an account removes its queued messages.
- Costs: Meta charges per utility conversation (check current India pricing). The reminder is
  the most frequent one; the job sends it only to confirmed guests who switched alerts on.
