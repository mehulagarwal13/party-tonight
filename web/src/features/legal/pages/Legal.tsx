import { Link } from "react-router-dom";

type Page = { title: string; body: { h: string; p: string }[] };

// TEMPLATES, not legal advice: a lawyer must review and complete these before real users sign up.
export const PAGES: Record<string, Page> = {
  terms: {
    title: "Terms of service",
    body: [
      { h: "What Project Party is", p: "Project Party lets hosts list small parties and lets verified guests book seats. We are a platform: we do not organise the parties and are not a party to the arrangement between a host and a guest." },
      { h: "Who can use it", p: "You must be 18 or older, and 21 or 25 for parties with alcohol where the law requires it. Everyone is verified before they can book or host." },
      { h: "Hosts", p: "Hosts must have permission to use their venue, follow local law and noise rules, describe their party honestly and accept the host agreement." },
      { h: "Guests", p: "Guests must behave respectfully, follow the house rules and not share other people's details." },
      { h: "Payments", p: "Guests pay the ticket price plus a platform fee. Money is held until a day after the party ends and then paid to the host, less our commission." },
      { h: "Ending an account", p: "We can suspend accounts that break these terms or the community guidelines." },
    ],
  },
  privacy: {
    title: "Privacy policy",
    body: [
      { h: "What we collect", p: "Your name, email, phone number, date of birth and profile details; your bookings; and, for hosts, a payout UPI id." },
      { h: "What other people see", p: "Other people see your first name, photo, age range and interests. They never see your phone number, email, surname or date of birth." },
      { h: "The exact address", p: "A party's exact address is shown only to the host and to guests with a confirmed booking." },
      { h: "Identity checks", p: "To verify you we ask for a photo of an ID and a selfie. Only our review team can see them, and we delete them as soon as we decide. We keep the result and a scrambled fingerprint of the ID number, which cannot be turned back into the number. It is used to stop one ID opening several accounts." },
      { h: "Photos, messages and wallet", p: "Photos you add to a finished party are public on that party's page until you or the host remove them. Messages between you and a host are private to the two of you. Credit in your wallet has no cash value and ends if you delete your account." },
      { h: "Your choices", p: "You can edit your profile at any time. You can download everything we hold about you from your profile page. You can delete your account yourself from your profile page. It erases your name, email, phone, photo and payout details. Open bookings, parties and payouts must be finished first, and records we must keep for payments and safety stay without your name." },
      { h: "Questions or complaints", p: "Write to our grievance officer using the details on the Grievance page. We acknowledge within 48 hours and answer within 30 days." },
    ],
  },
  grievance: {
    title: "Grievance officer",
    body: [
      { h: "Who to write to", p: "Grievance officer: [name to be filled in before launch]. Email: [grievance email to be filled in before launch]. Postal address: [registered office address to be filled in before launch]." },
      { h: "What you can write about", p: "Anything about how we handle your personal data, a listing or a person on Project Party that you believe breaks the law or our rules, or a decision about your account." },
      { h: "What happens next", p: "We acknowledge your message within 48 hours and give you an answer within 30 days. For a booking or payment problem, the fastest way is Help, then Write to us, from the booking itself." },
    ],
  },
  "host-agreement": {
    title: "Host agreement",
    body: [
      { h: "Your venue", p: "You confirm you may use the venue for a gathering and that your listing is honest: real photos, real address, real description." },
      { h: "Your guests", p: "You will look after your guests, keep to the house rules you published, and not share their details." },
      { h: "Getting paid", p: "Ticket money is held until a day after your party ends (three days while you are a new host), then paid to your UPI id, less our commission. A payout needs at least one guest checked in at the door. An open report holds the money until our team decides." },
      { h: "Cancelling", p: "If you cancel, every guest is refunded in full and you receive a strike. Three strikes end your ability to host." },
      { h: "Changing your payout account", p: "After you change your UPI id, payouts pause for 7 days to protect you if your account is taken over." },
    ],
  },
  community: {
    title: "Community guidelines",
    body: [
      { h: "Be kind", p: "No harassment, hate or unwanted advances. Respect people's boundaries and the host's rules." },
      { h: "Be honest", p: "Use real photos and real details. Do not pretend to be someone else." },
      { h: "Stay safe", p: "Use the report button if something feels wrong. Reports during a party are looked at first." },
      { h: "Keep it off the app only if you must", p: "Pay and chat through Project Party so we can protect you." },
    ],
  },
  refunds: {
    title: "Refund policy",
    body: [
      { h: "If you cancel", p: "You get back a share of your ticket price, set by the party's policy and how far ahead you cancel. The platform fee is not refunded." },
      { h: "Flexible", p: "100% of the ticket up to 24 hours before; 50% within 24 hours." },
      { h: "Moderate", p: "100% up to 72 hours before; 50% from 72 to 24 hours before; nothing within 24 hours." },
      { h: "Strict", p: "50% up to 72 hours before; nothing after that." },
      { h: "If the host cancels", p: "You get everything back, including the platform fee, automatically." },
      { h: "If a payment arrives too late", p: "If your seats were released before your payment arrived, you are refunded in full." },
    ],
  },
};

export function Legal({ slug }: { slug: string }) {
  const page = PAGES[slug];
  return (
    <article className="space-y-5 py-4">
      <h1 className="text-3xl">{page.title}</h1>
      <p role="note" className="rounded-xl border border-warning p-3 text-sm text-warning">This is a template, not legal advice. It will be reviewed by a lawyer before launch.</p>
      {page.body.map((s) => (
        <section key={s.h} className="space-y-1">
          <h2 className="text-xl">{s.h}</h2>
          <p>{s.p}</p>
        </section>
      ))}
      <nav className="flex flex-wrap gap-4 border-t border-border pt-4 text-sm text-muted" aria-label="Legal pages">
        {Object.entries(PAGES).map(([key, p]) => <Link key={key} to={`/${key}`} className="underline">{p.title}</Link>)}
      </nav>
    </article>
  );
}
