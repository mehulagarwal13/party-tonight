import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, Plus, Sparkles, Tag } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Checklist } from "../components/Checklist";
import { SuperhostCard } from "../components/SuperhostCard";
import { AnnounceSheet } from "../components/dash/AnnounceSheet";
import { Attention } from "../components/dash/Attention";
import { HeadlineCard } from "../components/dash/HeadlineCard";
import { PartyMiniCard } from "../components/dash/PartyMiniCard";
import { joinRows } from "../components/dash/types";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { EmptyState } from "../../../components/ui/EmptyState";
import { LoadError } from "../../../components/ui/LoadError";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { useAuth } from "../../../app/auth";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { Dashboard, HostHome, HostPayout, PartySummary } from "../../../lib/types";
import { STATUS_LABEL } from "../options";

const PAYOUT_TONE: Record<string, string> = {
  paid: "bg-success/15 text-success",
  released: "bg-success/15 text-success",
  held: "bg-warning/15 text-warning",
  paused: "bg-warning/15 text-warning",
  processing: "bg-warning/15 text-warning",
  failed: "bg-danger/10 text-danger",
};
const PAYOUT_LABEL: Record<string, string> = { paid: "Paid", released: "Approved", processing: "Sending", failed: "We are on it", held: "Needs review", paused: "On hold" };

/** What was paid and what is on its way, in plain words. */
function PayoutHistory() {
  const q = useQuery({ queryKey: ["host-payouts"], queryFn: () => api<HostPayout[]>("/host/payouts"), retry: false });
  if (!q.data || q.data.length === 0) return null;
  return (
    <section className="space-y-3" aria-label="Your payouts">
      <h2 className="text-2xl">Payouts</h2>
      <ul className="space-y-2.5">
        {q.data.map((p) => (
          <li key={p.party_id} className="rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate font-medium">{p.party_title}</p>
                <p className="text-sm text-muted">{p.note}</p>
                {p.tds_paise > 0 && <p className="text-xs text-muted">TDS {formatPrice(p.tds_paise)} withheld · you receive {formatPrice(p.net_paise)}</p>}
                <ol className="mt-1 space-y-0.5 text-xs text-muted" aria-label="Payout steps">{p.timeline.map((s) => <li key={s.label} className={s.done ? "text-text" : ""}>{s.done ? "✓" : "○"} {s.label}{s.at ? ` · ${formatDateTime(s.at)}` : ""}</li>)}</ol>
                {p.reference && <p className="mt-1 text-xs text-muted">Bank reference {p.reference}{p.paid_at ? ` · ${formatDateTime(p.paid_at)}` : ""}</p>}
              </div>
              <div className="shrink-0 text-right">
                <p className="font-serif text-xl">{formatPrice(p.amount_paise)}</p>
                <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${PAYOUT_TONE[p.status] ?? "bg-border text-text/70"}`}>{PAYOUT_LABEL[p.status] ?? p.status}</span>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Host level in words: new hosts see how far they are from trusted, trusted hosts get the badge. */
function TrustBadge({ trust }: { trust: HostHome["trust"] }) {
  return trust.trusted ? (
    <Chip tone="success" icon={<BadgeCheck className="size-3.5" />}>Trusted host</Chip>
  ) : (
    <div className="flex items-center gap-2" title={`${trust.qualifying} of ${trust.needed} good parties so far`}>
      <Chip icon={<Sparkles className="size-3.5" />}>New host</Chip>
      <ProgressBar className="w-16" value={trust.qualifying} max={trust.needed} label={`${trust.qualifying} of ${trust.needed} parties to become a trusted host`} />
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-4" aria-hidden>
      <Skeleton className="h-72 !rounded-[28px]" />
      <Skeleton className="h-6 w-1/2" />
      <Skeleton className="h-16" />
      <Skeleton className="h-44 !rounded-3xl" />
    </div>
  );
}

export function HostDashboard() {
  const { user } = useAuth();
  const parties = useQuery({ queryKey: ["host-parties"], queryFn: () => api<PartySummary[]>("/host/parties"), retry: false });
  // Hosting needs a verified account and a finished host setup: say so instead of showing an error.
  const needsSetup = parties.error instanceof ApiError && ["not_verified", "not_host"].includes(parties.error.code);
  const home = useQuery({ queryKey: ["host-home"], queryFn: () => api<HostHome>("/host/home"), enabled: !needsSetup && !parties.isPending, retry: false, refetchInterval: 60_000 });
  const dash = useQuery({ queryKey: ["host-dashboard"], queryFn: () => api<Dashboard>("/host/dashboard"), enabled: !needsSetup && !parties.isPending, retry: false });
  const [announce, setAnnounce] = useState<{ id: string; title: string } | null>(null);

  const rows = joinRows(parties.data ?? [], dash.data);
  const [now] = useState(() => Date.now()); // fixed for this visit: "coming up" does not reshuffle while you read
  const upcoming = rows
    .filter((p) => p.status === "live" && (!p.start_at || new Date(p.start_at).getTime() >= now - 6 * 3600_000))
    .sort((a, b) => (a.start_at ?? "").localeCompare(b.start_at ?? "")); // soonest first
  const unfinished = rows.filter((p) => !["live", "completed", "cancelled"].includes(p.status));
  const past = rows.filter((p) => !upcoming.includes(p) && !unfinished.includes(p));
  const t = dash.data?.totals;
  const first = user?.full_name.split(" ")[0] ?? "";

  return (
    <section className="space-y-6 py-2 pb-28 md:pb-6">
      <header className="flex items-end justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm text-muted">{first ? `Hi ${first}` : "Hosting"}</p>
          <h1 className="text-3xl">Your parties</h1>
        </div>
        {home.data && <TrustBadge trust={home.data.trust} />}
      </header>

      {needsSetup && (
        <Card className="space-y-3">
          <p className="font-serif text-xl">One step before you host</p>
          <p className="text-sm text-muted">Hosts are verified so guests can trust them. Confirm your identity and phone, then set up where we send your earnings.</p>
          <Link to="/verify"><Button full>Verify my account</Button></Link>
        </Card>
      )}
      {parties.isError && !needsSetup && <LoadError message="Could not load your parties." onRetry={() => void parties.refetch()} />}
      {home.isError && !needsSetup && <LoadError message="Could not load your dashboard." onRetry={() => void home.refetch()} />}
      {!needsSetup && !parties.isError && (parties.isPending || home.isPending) && <DashboardSkeleton />}

      {!needsSetup && home.data && (
        <>
          <HeadlineCard home={home.data} />
          {t && t.strikes > 0 && (
            <p role="status" className="rounded-2xl border border-warning p-3 text-sm text-warning">
              {t.strikes} of 3 strikes from cancelled parties. Three strikes pause your hosting.
            </p>
          )}
          <Checklist />
          <SuperhostCard />
          <Attention home={home.data} />
        </>
      )}

      {!needsSetup && parties.data && (
        <>
          <section aria-label="Upcoming parties" className="space-y-3">
            <div className="flex items-end justify-between gap-3">
              <h2 className="text-2xl">Coming up</h2>
              {t && <span className="pb-1 text-sm text-muted">{t.seats_sold} seats sold</span>}
            </div>
            {upcoming.length === 0 ? (
              <EmptyState icon={Sparkles} title={rows.length === 0 ? "Host your first party" : "Nothing coming up"} text="Create a listing in about 10 minutes. We review it, then it goes live.">
                <Link to="/host/new"><Button>Host a party</Button></Link>
              </EmptyState>
            ) : (
              <ul className="space-y-3">
                {upcoming.map((p) => <li key={p.id}><PartyMiniCard p={p} onAnnounce={setAnnounce} /></li>)}
              </ul>
            )}
          </section>

          {unfinished.length > 0 && (
            <section aria-label="Drafts and reviews" className="space-y-3">
              <h2 className="text-2xl">Drafts and reviews</h2>
              <ul className="space-y-2">
                {unfinished.map((p) => (
                  <li key={p.id}>
                    <Link to={p.status === "draft" || p.status === "rejected" ? `/host/p/${p.id}/edit` : `/host/p/${p.id}`} className="press flex min-h-14 items-center justify-between gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
                      <span className="min-w-0"><span className="block truncate font-medium">{p.title}</span><span className="block truncate text-sm text-muted">{formatDateTime(p.start_at) || "Details not filled in yet"}</span></span>
                      <Chip>{STATUS_LABEL[p.status] ?? p.status}</Chip>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {past.length > 0 && (
            <section aria-label="Past parties" className="space-y-3">
              <h2 className="text-2xl">Past parties</h2>
              <ul className="space-y-2">
                {past.map((p) => (
                  <li key={p.id}>
                    <Link to={`/host/p/${p.id}`} className="press flex min-h-14 items-center justify-between gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
                      <span className="min-w-0"><span className="block truncate font-medium">{p.title}</span><span className="block truncate text-sm text-muted">{formatDateTime(p.start_at)} · {p.seats_sold} seats</span></span>
                      <span className="shrink-0 font-semibold">{p.expected_payout_paise > 0 ? formatPrice(p.expected_payout_paise) : ""}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <Link to="/host/codes" className="press flex min-h-14 items-center gap-3 rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60">
            <span aria-hidden className="grid size-10 place-items-center rounded-xl bg-border/60"><Tag className="size-5" /></span>
            <span className="flex-1 leading-tight"><span className="block font-medium">Discount codes</span><span className="block text-sm text-muted">Give friends or followers a deal</span></span>
          </Link>

          <PayoutHistory />
        </>
      )}

      {!needsSetup && (
        <div className="pointer-events-none fixed inset-x-4 bottom-[calc(5.75rem_+_env(safe-area-inset-bottom))] z-20 mx-auto max-w-md md:sticky md:inset-x-auto md:bottom-6 md:ml-auto md:mr-0 md:w-fit">
          <Link to="/host/new" className="press pointer-events-auto flex h-14 items-center justify-center gap-2 rounded-full bg-primary px-7 text-base font-semibold text-on-primary shadow-lift">
            <Plus aria-hidden className="size-5" />Host a party
          </Link>
        </div>
      )}
      <AnnounceSheet party={announce} onClose={() => setAnnounce(null)} />
    </section>
  );
}
