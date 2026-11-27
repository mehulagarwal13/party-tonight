import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { BookingOut } from "../../../lib/types";

const LABEL: Record<string, string> = {
  requested: "Waiting for host",
  pending_payment: "Pay to confirm",
  confirmed: "Confirmed",
  checked_in: "Checked in",
  completed: "Attended",
  expired: "Expired",
  rejected: "Declined",
  cancelled_by_guest: "Cancelled",
  cancelled_by_host: "Cancelled by host",
  refunded: "Refunded",
};
const API_URL = import.meta.env.VITE_API_URL ?? "";

export function TicketsPage() {
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const list = useQuery({ queryKey: ["my-bookings", scope], queryFn: () => api<BookingOut[]>(`/me/bookings?scope=${scope}`) });
  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl">My tickets</h1>
      <div className="flex gap-2" role="tablist">
        <FilterChip label="Upcoming" active={scope === "upcoming"} onClick={() => setScope("upcoming")} />
        <FilterChip label="Past" active={scope === "past"} onClick={() => setScope("past")} />
      </div>
      {list.isPending && <Skeleton className="h-24" />}
      {list.data?.length === 0 && <p className="py-12 text-center text-muted">{scope === "upcoming" ? "No upcoming parties yet. Find one on the home page." : "Nothing here yet."}</p>}
      <ul className="space-y-3">
        {list.data?.map((b) => (
          <li key={b.id}>
            <Link to={`/tickets/${b.id}`}>
              <Card className="flex gap-3 !p-3">
                {b.cover_url ? <img src={`${API_URL}${b.cover_url}`} alt="" className="h-20 w-20 shrink-0 rounded-xl object-cover" /> : <div aria-hidden className="h-20 w-20 shrink-0 rounded-xl border border-border" />}
                <div className="min-w-0 space-y-1">
                  <p className="truncate font-serif text-lg">{b.party_title}</p>
                  <p className="truncate text-sm text-muted">{formatDateTime(b.start_at)}{b.area_label ? ` · ${b.area_label}` : ""}</p>
                  <Chip>{LABEL[b.status] ?? b.status}</Chip>
                </div>
              </Card>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
