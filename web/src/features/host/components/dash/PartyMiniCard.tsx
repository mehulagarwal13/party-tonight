import { Megaphone, ScanLine, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Chip } from "../../../../components/ui/Chip";
import { ProgressBar } from "../../../../components/ui/ProgressBar";
import { formatDateTime } from "../../../../lib/datetime";
import type { DashboardRow } from "./types";
import { rupees } from "./money";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** One upcoming party: photo, date, how full it is, and the three things a host does most. */
export function PartyMiniCard({ p, onAnnounce }: { p: DashboardRow; onAnnounce: (p: { id: string; title: string }) => void }) {
  const pct = p.capacity ? Math.round((p.seats_sold / p.capacity) * 100) : 0;
  const left = p.capacity ? Math.max(0, p.capacity - p.seats_sold) : null;
  const status = pct >= 100 ? <Chip tone="dark">Sold out</Chip> : pct >= 75 ? <Chip tone="warning">Almost full</Chip> : p.status === "live" ? <Chip tone="success">Live</Chip> : null;
  const action = "press inline-flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-xl bg-border/50 px-2 text-sm font-medium";
  return (
    <article data-party-card className="space-y-3 rounded-3xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
      <Link to={`/host/p/${p.id}`} className="press flex gap-3">
        {p.cover_url ? (
          <img src={`${API_URL}${p.cover_url}`} alt="" width={80} height={80} loading="lazy" decoding="async" className="size-20 shrink-0 rounded-2xl bg-border object-cover" />
        ) : (
          <div aria-hidden className="size-20 shrink-0 rounded-2xl bg-border/60" />
        )}
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex items-start justify-between gap-2">
            <p className="line-clamp-2 font-serif text-lg leading-tight">{p.title}</p>
            {status}
          </div>
          <p className="truncate text-sm text-muted">{[formatDateTime(p.start_at), p.area_label].filter(Boolean).join(" · ")}</p>
        </div>
      </Link>
      {p.capacity ? (
        <div className="space-y-1.5">
          <div className="flex items-baseline justify-between text-sm">
            <span><span className="font-semibold">{pct}%</span> sold<span className="text-muted"> · {p.seats_sold} of {p.capacity}{left ? `, ${left} left` : ""}</span></span>
            {p.expected_payout_paise > 0 && <span className="font-medium">{rupees(p.expected_payout_paise)}</span>}
          </div>
          <ProgressBar value={p.seats_sold} max={p.capacity} label={`${p.title}: ${pct}% of seats sold`} tone={pct >= 100 ? "success" : "accent"} />
        </div>
      ) : null}
      <div className="flex gap-2">
        <Link to={`/host/p/${p.id}/guests`} className={action}><Users aria-hidden className="size-4" />Guests</Link>
        <Link to={`/host/p/${p.id}/scan`} className={action}><ScanLine aria-hidden className="size-4" />Scan</Link>
        <button type="button" onClick={() => onAnnounce({ id: p.id, title: p.title })} className={action}><Megaphone aria-hidden className="size-4" />Announce</button>
      </div>
    </article>
  );
}
