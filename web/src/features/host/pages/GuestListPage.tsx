import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import type { GuestList, GuestRow } from "../../../lib/types";

const TABS = [
  ["requested", "Requests"],
  ["pending_payment", "Waiting to pay"],
  ["confirmed", "Confirmed"],
  ["checked_in", "Checked in"],
] as const;
type Tab = (typeof TABS)[number][0];

export function GuestListPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>("requested");
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);

  const key = ["guests", id, tab, q.trim()];
  const list = useQuery({
    queryKey: key,
    queryFn: () => api<GuestList>(`/host/parties/${id}/guests?status=${tab}${q.trim() ? `&q=${encodeURIComponent(q.trim())}` : ""}`),
    refetchInterval: 10_000, // new requests and payments show up without a reload
    retry: false,
  });

  const act = useMutation({
    mutationFn: (v: { path: string }) => api<unknown>(v.path, { method: "POST" }),
    onSuccess: () => {
      setError(null);
      void qc.invalidateQueries({ queryKey: ["guests", id] });
      void qc.invalidateQueries({ queryKey: ["checkin-summary", id] });
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });

  if (list.isError && !list.data) return <p className="py-16 text-center text-muted">Party not found.</p>;

  const actions = (g: GuestRow) => {
    if (g.status === "requested")
      return (
        <div className="flex gap-2">
          <Button className="h-11" onClick={() => act.mutate({ path: `/host/bookings/${g.booking_id}/approve` })} disabled={act.isPending}>Approve</Button>
          <Button className="h-11" variant="outline" onClick={() => act.mutate({ path: `/host/bookings/${g.booking_id}/reject` })} disabled={act.isPending}>Decline</Button>
        </div>
      );
    if (g.status === "confirmed")
      return (
        <Button className="h-11" variant="outline" onClick={() => act.mutate({ path: `/host/parties/${id}/bookings/${g.booking_id}/check-in` })} disabled={act.isPending}>
          Check in
        </Button>
      );
    return null;
  };

  return (
    <section className="space-y-4 py-2">
      <div className="space-y-1">
        <Link to={`/host/p/${id}`} className="text-sm text-muted underline">← Back to party</Link>
        <h1 className="text-2xl">Guests</h1>
      </div>

      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="tablist" aria-label="Guest status">
        {TABS.map(([value, label]) => (
          <FilterChip key={value} label={`${label} ${list.data?.counts[value] ?? ""}`.trim()} active={tab === value} onClick={() => setTab(value)} />
        ))}
      </div>

      <input
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search by first name"
        aria-label="Search guests"
        maxLength={40}
        className="h-12 w-full rounded-xl border border-border bg-surface px-4 text-base outline-none focus:border-primary"
      />

      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {list.isPending && <Skeleton className="h-24" />}
      {list.data?.guests.length === 0 && <p className="py-10 text-center text-muted">{q.trim() ? "Nobody matches." : "Nobody here yet."}</p>}

      <ul className="space-y-3">
        {list.data?.guests.map((g) => (
          <li key={g.booking_id} className="space-y-3 rounded-2xl border border-border bg-surface p-4">
            <div className="flex items-center gap-3">
              <Avatar url={g.photo_url} name={g.first_name} size={48} />
              <div className="min-w-0">
                <p className="font-medium">{g.first_name}</p>
                <p className="text-sm text-muted">{g.age_range} · {g.quantity} guest{g.quantity === 1 ? "" : "s"} · {g.tier_name}</p>
              </div>
            </div>
            {g.request_note && <p className="rounded-xl border border-border p-3 text-sm">“{g.request_note}”</p>}
            {actions(g)}
          </li>
        ))}
      </ul>
    </section>
  );
}
