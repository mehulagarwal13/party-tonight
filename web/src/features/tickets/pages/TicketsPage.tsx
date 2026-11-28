import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Ticket } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { dateBadge, formatDateTime } from "../../../lib/datetime";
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

const TONE: Record<string, string> = {
  confirmed: "bg-success/15 text-success",
  checked_in: "bg-success/15 text-success",
  completed: "bg-border text-text/70",
  pending_payment: "bg-warning/15 text-warning",
  requested: "bg-warning/15 text-warning",
};

export function TicketsPage() {
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const list = useQuery({ queryKey: ["my-bookings", scope], queryFn: () => api<BookingOut[]>(`/me/bookings?scope=${scope}`) });
  return (
    <section className="space-y-5 py-2">
      <h1 className="text-4xl">My tickets</h1>
      <div className="flex gap-2">
        <FilterChip label="Upcoming" active={scope === "upcoming"} onClick={() => setScope("upcoming")} />
        <FilterChip label="Past" active={scope === "past"} onClick={() => setScope("past")} />
      </div>
      {list.isPending && <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-28" /></div>}
      {list.isError && !list.data && <p role="alert" className="text-danger">Could not load your tickets. <button className="underline" onClick={() => void list.refetch()}>Try again</button></p>}
      {list.data?.length === 0 && (
        <div className="mx-auto max-w-sm space-y-3 py-14 text-center">
          <div aria-hidden className="mx-auto grid size-20 place-items-center rounded-full bg-surface shadow-soft ring-1 ring-border/60"><Ticket className="size-9 text-muted" /></div>
          <p className="font-serif text-2xl">{scope === "upcoming" ? "No tickets yet" : "Nothing here yet"}</p>
          {scope === "upcoming" && <><p className="text-sm text-muted">Find a party you like and your QR ticket will live here.</p><Link to="/" className="inline-block rounded-2xl bg-primary px-6 py-3 text-sm font-medium text-on-primary shadow-soft">Browse parties</Link></>}
        </div>
      )}
      <ul className="space-y-3">
        {list.data?.map((b) => {
          const d = dateBadge(b.start_at);
          return (
            <li key={b.id}>
              <Link to={`/tickets/${b.id}`} className="group flex items-center gap-4 rounded-3xl bg-surface p-3 shadow-soft ring-1 ring-border/60 transition hover:-translate-y-0.5 hover:shadow-lift active:scale-[0.99]">
                <div className="relative size-24 shrink-0 overflow-hidden rounded-2xl bg-border">
                  {b.cover_url && <img src={`${API_URL}${b.cover_url}`} alt="" className="size-full object-cover" />}
                  <div className="absolute left-1.5 top-1.5 grid min-w-9 place-items-center rounded-lg bg-white/90 px-1.5 py-0.5 text-center leading-none text-black">
                    <span className="font-serif text-base">{d.day}</span><span className="text-[9px] font-semibold uppercase tracking-wider text-black/60">{d.mon}</span>
                  </div>
                </div>
                <div className="min-w-0 flex-1 space-y-1.5">
                  <p className="truncate font-serif text-xl leading-tight">{b.party_title}</p>
                  <p className="truncate text-sm text-muted">{formatDateTime(b.start_at)}{b.area_label ? ` · ${b.area_label}` : ""}</p>
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[b.status] ?? "bg-border/70 text-text/70"}`}>{LABEL[b.status] ?? b.status}</span>
                </div>
                <ChevronRight aria-hidden className="size-5 shrink-0 text-muted transition group-hover:translate-x-0.5" />
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
