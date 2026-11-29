import { useQuery } from "@tanstack/react-query";
import { Bookmark, Eye, Lightbulb, MessageCircle, Ticket } from "lucide-react";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import type { PartyInsights } from "../../../lib/types";

/** How a party is doing: who looked, saved, asked and booked, with a few plain suggestions. */
export function Insights({ partyId }: { partyId: string }) {
  const q = useQuery({ queryKey: ["insights", partyId], queryFn: () => api<PartyInsights>(`/host/parties/${partyId}/insights`), refetchInterval: 60_000, retry: false });
  if (q.isPending) return <Skeleton className="h-40" />;
  if (!q.data) return null;
  const d = q.data;
  const max = Math.max(1, ...d.views_last_7_days.map((v) => v.views));
  const stats: [typeof Eye, string, number][] = [
    [Eye, "Views", d.views],
    [Bookmark, "Saved", d.saves],
    [MessageCircle, "Questions", d.questions],
    [Ticket, "Booked", d.bookings],
  ];
  return (
    <section className="space-y-3 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60" aria-label="How this party is doing">
      <div className="flex items-baseline justify-between"><p className="font-serif text-xl">How it is doing</p>{d.views > 0 && <p className="text-sm text-muted">{d.conversion_percent}% of views booked</p>}</div>
      <dl className="grid grid-cols-4 gap-2 text-center">
        {stats.map(([Icon, label, value]) => (
          <div key={label} className="rounded-2xl bg-background p-2.5"><Icon aria-hidden className="mx-auto size-4 text-muted" /><dd className="mt-1 font-serif text-2xl leading-none">{value}</dd><dt className="mt-1 text-[11px] text-muted">{label}</dt></div>
        ))}
      </dl>
      <figure className="space-y-1">
        <div className="flex h-16 items-end gap-1.5" role="img" aria-label={`Views over the last 7 days: ${d.views_last_7_days.map((v) => v.views).join(", ")}`}>
          {d.views_last_7_days.map((v) => <div key={v.day} title={`${v.day}: ${v.views}`} className="flex-1 rounded-t bg-primary/80" style={{ height: `${Math.max(v.views ? 8 : 2, (v.views / max) * 100)}%`, opacity: v.views ? 1 : 0.2 }} />)}
        </div>
        <figcaption className="flex justify-between text-[11px] text-muted"><span>7 days ago</span><span>Views per day</span><span>Today</span></figcaption>
      </figure>
      {d.waitlist > 0 && <p className="text-sm text-muted">{d.waitlist} {d.waitlist === 1 ? "person is" : "people are"} on the waitlist for this party.</p>}
      {d.tips.length > 0 && (
        <ul className="space-y-2">{d.tips.map((t) => <li key={t} className="flex items-start gap-2 rounded-2xl bg-warning/10 p-3 text-sm"><Lightbulb aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />{t}</li>)}</ul>
      )}
    </section>
  );
}
