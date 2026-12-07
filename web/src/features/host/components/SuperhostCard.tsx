import { useQuery } from "@tanstack/react-query";
import { Check, Crown } from "lucide-react";
import { api } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { SuperhostOut } from "../../../lib/types";

const pct = (bps: number) => `${bps / 100}%`;

/** What a host is chasing: each Superhost target with its progress, and what the badge brings. */
export function SuperhostCard() {
  const q = useQuery({ queryKey: ["host-superhost"], queryFn: () => api<SuperhostOut>("/host/superhost"), retry: false });
  const s = q.data;
  if (!s) return null;
  const done = s.goals.filter((g) => g.done).length;
  return (
    <section aria-label="Superhost" className={`space-y-3 rounded-3xl p-5 shadow-soft ring-1 ${s.superhost ? "bg-sun/15 ring-sun" : "bg-surface ring-border/60"}`}>
      <div className="flex items-end justify-between gap-3">
        <h2 className="flex items-center gap-2 font-serif text-2xl"><Crown aria-hidden className="size-6 fill-sun text-amber-700" />{s.superhost ? "You're a Superhost" : "Become a Superhost"}</h2>
        <span className="text-sm text-muted">{done} of {s.goals.length}</span>
      </div>
      <p className="text-sm text-muted">
        {s.superhost && s.since ? `Since ${formatDateTime(s.since)}. ` : ""}
        Superhosts get a badge, a spot in Superhost picks on the home page and pay {pct(s.superhost_commission_bps)} commission instead of {pct(s.commission_bps)}. Checked every hour over the last 12 months; miss a target and the badge pauses.
      </p>
      <ul className="space-y-3">
        {s.goals.map((g) => {
          // "reliable" counts cancellations against a maximum, so its bar fills the wrong way: show it as used-up allowance.
          const share = g.key === "reliable" ? (g.done ? 1 : 0) : Math.min(g.progress / g.target, 1);
          return (
            <li key={g.key} className="space-y-1">
              <div className="flex items-start gap-3">
                <span aria-hidden className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full text-[11px] ${g.done ? "bg-success text-white" : "border border-border-strong/50"}`}>{g.done && <Check className="size-3" />}</span>
                <span className="min-w-0 flex-1 text-sm"><span className="font-medium">{g.title}</span> <span className="text-muted">· {g.text}</span></span>
                <span className="shrink-0 text-xs tabular-nums text-muted">{g.key === "reliable" ? `${g.progress} cancelled, max ${g.target}` : `${g.progress}/${g.target}`}</span>
              </div>
              <div role="progressbar" aria-label={g.title} aria-valuemin={0} aria-valuemax={1} aria-valuenow={share} className="ml-8 h-1.5 overflow-hidden rounded-full bg-border"><div className={`h-full transition-all ${g.done ? "bg-success" : "bg-accent"}`} style={{ width: `${share * 100}%` }} /></div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
