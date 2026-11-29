import { BadgeCheck, CalendarCheck, Lock, MessageCircle, PartyPopper, QrCode, Search, ShieldCheck, Ticket, Wallet, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";

type Step = [LucideIcon, string, string];

const GUEST_STEPS: Step[] = [
  [Search, "Find a party", "Browse small gatherings near you: house parties, rooftops, game nights. Filter by day, price and vibe."],
  [Ticket, "Book your seat", "Pick a ticket and pay securely. Some hosts approve guests first; you only pay once they say yes."],
  [QrCode, "Show your QR ticket", "The exact address and your QR code appear after your booking is confirmed. The host scans it at the door."],
];
const HOST_STEPS: Step[] = [
  [CalendarCheck, "List your party", "Describe it, add photos and tickets. Our team reviews new hosts before a listing goes live."],
  [MessageCircle, "Meet your guests", "Answer questions in the app, approve requests, and see each guest's track record."],
  [Wallet, "Get paid", "The money is held until after the party, then sent to your UPI id. A friend can scan tickets for you with a door link."],
];
const SAFETY: Step[] = [
  [ShieldCheck, "Everyone is verified", "Guests and hosts confirm a phone number and an ID before they can book or host. Photos of IDs are seen only by our review team and deleted once checked."],
  [Lock, "The address stays private", "The exact address is shared only with the host and guests whose booking is confirmed."],
  [Wallet, "Your money is protected", "Payments are held until the party has happened. If a host cancels, every guest is refunded in full, automatically."],
  [BadgeCheck, "Reports are taken seriously", "Report a person or a party at any time. Reports during a party are looked at first, and a report holds the host's payout."],
];
const FAQ: [string, string][] = [
  ["Does it cost anything to join?", "No. Guests pay the ticket price plus a small service fee, shown before you pay. Hosts pay a small commission only when they sell tickets."],
  ["What if the host cancels?", "You get everything back, including the service fee. We tell you straight away."],
  ["What if I cancel?", "You get back a share of the ticket price that depends on the party's cancellation policy and how far ahead you cancel. It is shown on the party page and again before you confirm. The service fee is not refunded."],
  ["Who can see my details?", "Other people see your first name, photo and age range only. Never your phone number, email, surname or date of birth."],
  ["Do I need to be 18?", "Yes. Some parties are 21+ or 25+ when alcohol is involved, and we check your age during verification."],
  ["How do hosts get paid?", "A day after the party (three days for new hosts), as long as enough guests were checked in and nobody has reported a problem."],
];

function Steps({ items }: { items: Step[] }) {
  return (
    <ol className="grid gap-3 sm:grid-cols-3">
      {items.map(([Icon, title, text], i) => (
        <li key={title} className="rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60">
          <span aria-hidden className="mb-3 grid size-10 place-items-center rounded-xl bg-border/60"><Icon className="size-5" /></span>
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">Step {i + 1}</p>
          <h3 className="mt-0.5 font-serif text-xl">{title}</h3>
          <p className="mt-1.5 text-sm leading-relaxed text-muted">{text}</p>
        </li>
      ))}
    </ol>
  );
}

/** Everything that explains the product lives here, so the home page can go straight to the parties. */
export function AboutPage() {
  return (
    <article className="mx-auto max-w-4xl space-y-12 py-4 md:py-8">
      <header className="space-y-4">
        <p className="inline-flex items-center gap-1.5 rounded-full bg-surface px-3 py-1 text-xs font-medium text-muted shadow-soft ring-1 ring-border/60"><PartyPopper aria-hidden className="size-3.5" />About Project Party</p>
        <h1 className="max-w-2xl text-4xl leading-[1.05] [text-wrap:balance] md:text-6xl">Small parties, real people.</h1>
        <p className="max-w-2xl text-lg text-muted">Project Party is a marketplace for small gatherings. Hosts list a house party, a rooftop or a game night. Guests book a seat, get a QR ticket and meet people who have all been verified.</p>
        <div className="flex flex-wrap gap-3 pt-1">
          <Link to="/" className="inline-flex h-12 items-center rounded-2xl bg-primary px-6 text-[15px] font-medium text-on-primary shadow-soft transition active:scale-[0.98]">Browse parties</Link>
          <Link to="/host" className="inline-flex h-12 items-center rounded-2xl border border-border-strong/40 bg-surface px-6 text-[15px] font-medium shadow-soft transition active:scale-[0.98]">Host a party</Link>
        </div>
      </header>

      <section className="space-y-4" aria-labelledby="guests"><h2 id="guests" className="text-3xl">For guests</h2><Steps items={GUEST_STEPS} /></section>
      <section className="space-y-4" aria-labelledby="hosts"><h2 id="hosts" className="text-3xl">For hosts</h2><Steps items={HOST_STEPS} /></section>

      <section className="space-y-4" aria-labelledby="safety">
        <h2 id="safety" className="text-3xl">How we keep it safe</h2>
        <ul className="grid gap-3 sm:grid-cols-2">
          {SAFETY.map(([Icon, title, text]) => (
            <li key={title} className="flex gap-4 rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60">
              <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-success/15 text-success"><Icon className="size-5" /></span>
              <div><h3 className="font-medium">{title}</h3><p className="mt-1 text-sm leading-relaxed text-muted">{text}</p></div>
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-4" aria-labelledby="faq">
        <h2 id="faq" className="text-3xl">Questions</h2>
        <div className="space-y-2.5">
          {FAQ.map(([q, a]) => (
            <details key={q} className="group rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
              <summary className="flex min-h-8 cursor-pointer list-none items-center justify-between gap-3 font-medium">{q}<span aria-hidden className="text-xl text-muted transition group-open:rotate-45">+</span></summary>
              <p className="mt-2 text-sm leading-relaxed text-muted">{a}</p>
            </details>
          ))}
        </div>
      </section>

      <p className="text-center text-sm text-muted">More: <Link to="/terms" className="underline">Terms</Link> · <Link to="/privacy" className="underline">Privacy</Link> · <Link to="/community" className="underline">Community guidelines</Link> · <Link to="/refunds" className="underline">Refund policy</Link></p>
    </article>
  );
}
