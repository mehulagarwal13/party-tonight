import { ArrowRight, CalendarClock, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import type { HostHome } from "../../../../lib/types";
import { Sparkbars } from "./Sparkbars";
import { rupees } from "./money";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });

/** The bold black card at the top: this month's money, what is paid and waiting, when the next payout lands. */
export function HeadlineCard({ home }: { home: HostHome }) {
  const next = home.next_payout;
  const total = home.paid_paise + home.waiting_paise + home.upcoming_paise;
  const parts = [
    ["Paid", home.paid_paise, "bg-success"],
    ["Waiting", home.waiting_paise, "bg-accent"],
    ["Coming up", home.upcoming_paise, "bg-white/40"],
  ] as const;
  return (
    <section aria-label="Your earnings" className="relative overflow-hidden rounded-[28px] bg-[#141311] p-5 text-[#f4eee3] shadow-lift ring-1 ring-white/10">
      <div aria-hidden className="pointer-events-none absolute -right-16 -top-20 size-56 rounded-full bg-accent/30 blur-3xl" />
      <div className="relative space-y-4">
        <div>
          <p className="text-sm opacity-70">This month</p>
          <p className="font-serif text-5xl leading-none tracking-tight">{rupees(home.month_paise)}</p>
        </div>

        {total > 0 && (
          <div className="space-y-2">
            <div aria-hidden className="flex h-2 gap-0.5 overflow-hidden rounded-full">
              {parts.map(([label, v, tone]) => v > 0 && <span key={label} className={`${tone} first:rounded-l-full last:rounded-r-full`} style={{ flexGrow: v, flexBasis: 0 }} />)}
            </div>
            <dl className="grid grid-cols-3 gap-2 text-sm">
              {parts.map(([label, v, tone]) => (
                <div key={label} className="min-w-0">
                  <dt className="flex items-center gap-1.5 text-xs opacity-70"><span aria-hidden className={`size-2 rounded-full ${tone}`} />{label}</dt>
                  <dd className="truncate font-semibold">{rupees(v)}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        <div className="flex items-start gap-3 rounded-2xl bg-white/10 p-3">
          <CalendarClock aria-hidden className="mt-0.5 size-5 shrink-0" />
          <p className="min-w-0 text-sm">
            {next ? (
              <>
                <span className="font-semibold">Next payout {rupees(next.amount_paise)}</span>
                <span className="block opacity-75">
                  {next.status === "expected" ? "expected" : "due"} {day(next.on)} · {next.party_title}
                </span>
              </>
            ) : (
              <span className="opacity-80">No payout waiting. Money is sent a day or three after a party ends.</span>
            )}
          </p>
        </div>

        {home.payout_handle_missing && total > 0 && (
          <Link to="/verify" className="press flex min-h-11 items-center gap-2 rounded-2xl bg-warning px-3 text-sm font-semibold text-on-warning">
            <TriangleAlert aria-hidden className="size-4 shrink-0" />
            <span className="flex-1">Add your UPI id so we can pay you</span>
            <ArrowRight aria-hidden className="size-4" />
          </Link>
        )}

        <Sparkbars bars={home.recent} />

        <Link to="/host/earnings" className="press flex min-h-11 items-center justify-between rounded-2xl bg-white/10 px-4 text-sm font-medium">
          Earnings statement
          <ArrowRight aria-hidden className="size-4" />
        </Link>
      </div>
    </section>
  );
}
