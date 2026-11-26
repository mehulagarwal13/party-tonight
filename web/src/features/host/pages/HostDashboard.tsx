import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { Dashboard, PartySummary } from "../../../lib/types";
import { STATUS_LABEL } from "../options";

const API_URL = import.meta.env.VITE_API_URL ?? "";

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
        {!needsSetup && <Link to="/host/new"><Button>Host a party</Button></Link>}
      </div>

      {t && (
        <dl className="grid grid-cols-2 gap-3" aria-label="Your numbers">
          {[
            ["Live parties", String(t.live_parties)],
            ["Seats sold", String(t.seats_sold)],
            ["Ticket sales", t.gross_paise === 0 ? "₹0" : formatPrice(t.gross_paise)],
            ["You will receive", t.expected_payout_paise === 0 ? "₹0" : formatPrice(t.expected_payout_paise)],
          ].map(([label, value]) => (
            <div key={label} className="rounded-2xl border border-border bg-surface p-4">
              <dt className="text-sm text-muted">{label}</dt>
              <dd className="font-serif text-2xl">{value}</dd>
            </div>
          ))}
        </dl>
      )}
      {t && t.strikes > 0 && (
        <p role="status" className="rounded-xl border border-warning p-3 text-sm text-warning">
          {t.strikes} of 3 strikes from cancelled parties. Three strikes pause your hosting.
        </p>
      )}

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
