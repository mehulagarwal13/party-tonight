import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { PartySummary } from "../../../lib/types";
import { STATUS_LABEL } from "../options";

const API_URL = import.meta.env.VITE_API_URL ?? "";

export function HostDashboard() {
  const { data, isPending, isError } = useQuery({ queryKey: ["host-parties"], queryFn: () => api<PartySummary[]>("/host/parties") });

  return (
    <section className="space-y-5 py-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-3xl">Your parties</h1>
        <Link to="/host/new"><Button>Host a party</Button></Link>
      </div>

      {isPending && <Skeleton className="h-28" />}
      {isError && <p role="alert" className="text-danger">Could not load your parties.</p>}
      {data?.length === 0 && (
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
            <li key={p.id} className="space-y-2">
              {editable ? <Link to={`/host/p/${p.id}/edit`}>{card}</Link> : card}
              {p.status === "live" && (
                <Link to={`/host/p/${p.id}/scan`} className="inline-flex h-11 items-center rounded-xl border border-border bg-surface px-4 text-sm font-medium">
                  Scan tickets
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
