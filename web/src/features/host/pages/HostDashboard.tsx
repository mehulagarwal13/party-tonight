import { useQuery } from "@tanstack/react-query";
import { PartyPopper, Ticket, Users, Wallet, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { Checklist } from "../components/Checklist";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { Dashboard, HostPayout, PartySummary } from "../../../lib/types";
import { STATUS_LABEL } from "../options";

const API_URL = import.meta.env.VITE_API_URL ?? "";

const PAYOUT_TONE: Record<string, string> = {
  paid: "bg-success/15 text-success",
  released: "bg-success/15 text-success",
  held: "bg-warning/15 text-warning",
  paused: "bg-warning/15 text-warning",
};
const PAYOUT_LABEL: Record<string, string> = { paid: "Paid", released: "Approved", held: "Needs review", paused: "On hold" };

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

export function HostDashboard() {
  const { data, isPending, isError, error } = useQuery({ queryKey: ["host-parties"], queryFn: () => api<PartySummary[]>("/host/parties"), retry: false });
  // Hosting needs a verified account and a finished host setup: say so instead of showing an error.
  const needsSetup = error instanceof ApiError && ["not_verified", "not_host"].includes(error.code);
  const stats = useQuery({ queryKey: ["host-dashboard"], queryFn: () => api<Dashboard>("/host/dashboard") });
  const t = needsSetup ? undefined : stats.data?.totals;

  return (
    <section className="space-y-5 py-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl">Your parties</h1>
        {!needsSetup && (
          <div className="flex items-center gap-2">
            <Link to="/host/earnings" className="text-sm underline">Earnings</Link>
            <Link to="/host/codes" className="text-sm underline">Codes</Link>
            <Link to="/host/new"><Button>Host a party</Button></Link>
          </div>
        )}
      </div>

      {t && (
        <dl className="grid grid-cols-2 gap-3" aria-label="Your numbers">
          {([
            [PartyPopper, "Live parties", String(t.live_parties)],
            [Users, "Seats sold", String(t.seats_sold)],
            [Ticket, "Ticket sales", t.gross_paise === 0 ? "₹0" : formatPrice(t.gross_paise)],
            [Wallet, "You will receive", t.expected_payout_paise === 0 ? "₹0" : formatPrice(t.expected_payout_paise)],
          ] as [LucideIcon, string, string][]).map(([Icon, label, value]) => (
            <div key={label} className="rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
              <span aria-hidden className="mb-3 grid size-9 place-items-center rounded-xl bg-border/60"><Icon className="size-[18px]" /></span>
              <dt className="text-sm text-muted">{label}</dt>
              <dd className="font-serif text-3xl leading-tight">{value}</dd>
            </div>
          ))}
        </dl>
      )}
      {t && t.strikes > 0 && (
        <p role="status" className="rounded-xl border border-warning p-3 text-sm text-warning">
          {t.strikes} of 3 strikes from cancelled parties. Three strikes pause your hosting.
        </p>
      )}

      {!needsSetup && <Checklist />}
      {!needsSetup && <PayoutHistory />}

      {isPending && <Skeleton className="h-28" />}
      {needsSetup && (
        <Card className="space-y-3">
          <p className="font-serif text-xl">One step before you host</p>
          <p className="text-sm text-muted">Hosts are verified so guests can trust them. Confirm your identity and phone, then set up where we send your earnings.</p>
          <Link to="/verify"><Button full>Verify my account</Button></Link>
        </Card>
      )}
      {isError && !needsSetup && <p role="alert" className="text-danger">Could not load your parties.</p>}
      {!needsSetup && data?.length === 0 && (
        <Card className="space-y-2 text-center">
          <p className="font-serif text-xl">No parties yet</p>
          <p className="text-sm text-muted">Create your first listing in about 10 minutes.</p>
        </Card>
      )}

      <ul className="space-y-3">
        {data?.map((p) => {
          const editable = p.status === "draft" || p.status === "rejected";
          const card = (
            <Card className="flex gap-3 !p-3">
              {p.cover_url ? (
                <img src={`${API_URL}${p.cover_url}`} alt="" className="h-20 w-20 shrink-0 rounded-xl object-cover" />
              ) : (
                <div aria-hidden className="h-20 w-20 shrink-0 rounded-xl border border-border" />
              )}
              <div className="min-w-0 space-y-1">
                <p className="truncate font-serif text-lg">{p.title}</p>
                <p className="truncate text-sm text-muted">{[formatDateTime(p.start_at), p.area_label].filter(Boolean).join(" · ") || "Details not filled in yet"}</p>
                <div className="flex items-center gap-2">
                  <Chip>{STATUS_LABEL[p.status] ?? p.status}</Chip>
                  {p.capacity ? <span className="text-sm text-muted">{p.seats_sold}/{p.capacity} seats</span> : null}
                </div>
              </div>
            </Card>
          );
          return (
            <li key={p.id}>
              <Link to={editable ? `/host/p/${p.id}/edit` : `/host/p/${p.id}`}>{card}</Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
