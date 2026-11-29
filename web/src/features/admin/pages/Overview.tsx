import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";
import type { DayPoint, Metrics } from "../../../lib/types";

const RANGES = [[7, "7 days"], [30, "30 days"], [90, "90 days"]] as const;
const money = (p: number) => (p === 0 ? "₹0" : formatPrice(p));

/** Bars for daily takings. Plain SVG: nothing to download, readable by screen readers through its table. */
function Bars({ points }: { points: DayPoint[] }) {
  const max = Math.max(1, ...points.map((p) => p.gmv_paise));
  const w = 100 / points.length;
  return (
    <figure className="space-y-2">
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="Daily takings" className="h-40 w-full overflow-visible">
        {[0.25, 0.5, 0.75].map((g) => <line key={g} x1="0" x2="100" y1={40 - g * 36} y2={40 - g * 36} stroke="currentColor" strokeOpacity="0.1" strokeWidth="0.2" vectorEffect="non-scaling-stroke" />)}
        {points.map((p, i) => {
          const h = (p.gmv_paise / max) * 36;
          return <rect key={p.day} x={i * w + w * 0.15} y={40 - h} width={w * 0.7} height={Math.max(h, p.gmv_paise > 0 ? 0.6 : 0)} rx="0.6" className="fill-primary"><title>{`${p.day}: ${money(p.gmv_paise)}, ${p.bookings} booking${p.bookings === 1 ? "" : "s"}`}</title></rect>;
        })}
      </svg>
      <figcaption className="flex justify-between text-xs text-muted"><span>{points[0]?.day}</span><span>Highest day {money(max === 1 ? 0 : max)}</span><span>{points.at(-1)?.day}</span></figcaption>
      <table className="sr-only"><caption>Daily takings</caption><tbody>{points.map((p) => <tr key={p.day}><th>{p.day}</th><td>{money(p.gmv_paise)}</td><td>{p.bookings} bookings</td></tr>)}</tbody></table>
    </figure>
  );
}

const Stat = ({ label, value, hint }: { label: string; value: string; hint?: string }) => (
  <div className="rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
    <dt className="text-sm text-muted">{label}</dt>
    <dd className="font-serif text-3xl leading-tight">{value}</dd>
    {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
  </div>
);

/** The business at a glance: money, growth, and what is waiting for the team. */
export function Overview({ go }: { go: (tab: "Listings" | "People verification" | "Reports" | "Payouts") => void }) {
  const [days, setDays] = useState<number>(30);
  const q = useQuery({ queryKey: ["admin", "metrics", days], queryFn: () => api<Metrics>(`/admin/metrics?days=${days}`) });
  if (q.isPending) return <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-52" /></div>;
  if (q.isError || !q.data) return <p role="alert" className="py-8 text-center text-danger">Could not load the numbers. <button className="underline" onClick={() => void q.refetch()}>Try again</button></p>;
  const m = q.data;
  const queue = (n: number, label: string, tab: "Listings" | "People verification" | "Reports" | "Payouts", urgent = false) => (
    <button key={label} type="button" onClick={() => go(tab)} className={`flex items-center justify-between rounded-2xl p-4 text-left shadow-soft ring-1 transition active:scale-[0.99] ${n > 0 ? (urgent ? "bg-danger/10 ring-danger/40" : "bg-warning/10 ring-warning/40") : "bg-surface ring-border/60"}`}>
      <span className="text-sm font-medium">{label}</span><span className="font-serif text-2xl">{n}</span>
    </button>
  );
  return (
    <div className="space-y-6">
      <div className="flex gap-2">{RANGES.map(([d, label]) => <FilterChip key={d} label={label} active={days === d} onClick={() => setDays(d)} />)}</div>

      <section aria-label="Waiting for the team" className="space-y-2">
        <h2 className="text-xl">Waiting for the team</h2>
        <div className="grid gap-2 sm:grid-cols-2">
          {queue(m.queues.urgent_reports, "Urgent reports", "Reports", true)}
          {queue(m.queues.open_reports, "Open reports", "Reports")}
          {queue(m.queues.listings_in_review, "Listings to review", "Listings")}
          {queue(m.queues.verifications_waiting, "People to verify", "People verification")}
          {queue(m.queues.held_payouts, "Payouts held for a decision", "Payouts")}
          {queue(m.queues.payouts_to_send, `To send: ${money(m.queues.payouts_to_send_paise)}`, "Payouts")}
        </div>
        {m.queues.emails_failing > 0 && <p role="alert" className="text-sm text-danger">{m.queues.emails_failing} email{m.queues.emails_failing === 1 ? " is" : "s are"} failing to send. Check the mail settings.</p>}
      </section>

      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Business numbers">
        <Stat label="Guests paid" value={money(m.gmv_paise)} hint={`${m.bookings} bookings, ${m.seats} seats`} />
        <Stat label="Our revenue" value={money(m.platform_revenue_paise)} hint="fees + commission" />
        <Stat label="Refunded" value={money(m.refunded_paise)} hint={`${m.refund_rate_percent}% of what was paid`} />
        <Stat label="Paid to hosts" value={money(m.paid_out_paise)} hint={`${m.parties_completed} parties finished`} />
        <Stat label="New people" value={String(m.new_users)} hint={`${m.verified_people} verified`} />
        <Stat label="New hosts" value={String(m.new_hosts)} />
        <Stat label="Live parties" value={String(m.live_parties)} />
        <Stat label="Net takings" value={money(m.net_paise)} hint="paid minus refunded" />
      </dl>

      <section className="space-y-2" aria-label="Daily takings"><h2 className="text-xl">Takings by day</h2><div className="rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60"><Bars points={m.daily} /></div></section>

      <div className="grid gap-4 sm:grid-cols-2">
        {([["Top hosts", m.top_hosts], ["Top parties", m.top_parties]] as const).map(([title, rows]) => (
          <section key={title} className="space-y-2"><h2 className="text-xl">{title}</h2>
            {rows.length === 0 ? <p className="text-sm text-muted">Nothing sold in this period.</p> : (
              <ol className="space-y-2">{rows.map((r, i) => <li key={r.id} className="flex items-center justify-between gap-3 rounded-2xl bg-surface p-3 text-sm shadow-soft ring-1 ring-border/60"><span className="min-w-0 truncate"><span className="mr-2 text-muted">{i + 1}.</span>{r.name}</span><span className="shrink-0 font-medium">{money(r.sales_paise)} <span className="font-normal text-muted">· {r.seats} seat{r.seats === 1 ? "" : "s"}</span></span></li>)}</ol>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
