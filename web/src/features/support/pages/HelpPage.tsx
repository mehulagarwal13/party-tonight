import { LifeBuoy, MessageSquare } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";

const FAQ: [string, string][] = [
  ["How do I get my money back if I cancel?", "Open the ticket and tap Cancel: it shows exactly what you would get back before you confirm. The service fee is not refunded. Refunds go to the card or UPI you paid with and usually show within 5 to 7 working days. Open Receipt and refund status on the ticket to see where it is."],
  ["The host cancelled. What happens?", "You get everything back, including the service fee, automatically."],
  ["I was charged but have no ticket.", "Wait a minute and open My tickets: confirmation can take a moment. If it still is not there, write to us from the booking and we will fix it or refund you."],
  ["Can I give my ticket to a friend?", "Yes, once, until 2 hours before the start: open the ticket and tap Give this ticket to a friend. Your QR code stops working at once. A ticket you give away cannot be cancelled for a refund."],
  ["Where is the address?", "Guests with a confirmed booking see the exact address on their ticket. Everyone else sees only the area."],
  ["How do I report a problem or feel unsafe?", "Use Report on the party or the person's profile, or write to us and choose Safety. During a party, tell the host or a door team member. In an emergency call 112."],
  ["How do I host?", "Verify your identity and phone, accept the host agreement, and create a listing. Our team reviews new hosts' parties before they go live. The checklist on the Host page shows the steps."],
  ["When do hosts get paid?", "After the party, once guests have been checked in and there are no open reports or chargebacks. New hosts wait 3 days, trusted hosts 1 day."],
];

export function HelpPage() {
  const { user } = useAuth();
  return (
    <section className="mx-auto max-w-2xl space-y-6 py-4">
      <div className="space-y-2"><h1 className="text-3xl md:text-4xl">Help</h1><p className="text-muted">Quick answers, and a way to reach a person.</p></div>
      <div className="space-y-3 rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60">
        <p className="flex items-center gap-2 font-serif text-xl"><MessageSquare aria-hidden className="size-5" />Write to us</p>
        <p className="text-sm text-muted">We reply in the app and send you an alert.</p>
        {user ? (
          <div className="flex flex-wrap gap-3"><Link to="/help/new"><Button>Write a message</Button></Link><Link to="/help/messages"><Button variant="outline">My messages</Button></Link></div>
        ) : <Link to="/login?next=/help/new"><Button>Sign in to write to us</Button></Link>}
      </div>
      <ul className="space-y-2">{FAQ.map(([q, a]) => (
        <li key={q}><details className="group rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60"><summary className="min-h-11 cursor-pointer list-none font-medium marker:content-none">{q}</summary><p className="mt-2 text-sm leading-relaxed text-muted">{a}</p></details></li>
      ))}</ul>
      <p className="flex items-center gap-2 text-sm text-muted"><LifeBuoy aria-hidden className="size-4" />In an emergency call 112 first.</p>
    </section>
  );
}
