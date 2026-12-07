import { MemoriesSection } from "../../party/components/MemoriesSection";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { Chip } from "../../../components/ui/Chip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { PartyOut } from "../../../lib/types";
import { CancelPanel } from "../components/CancelPanel";
import { DoorStaff } from "../components/DoorStaff";
import { Insights } from "../components/Insights";
import { ShareParty } from "../components/ShareParty";
import { RepeatPanel, TeamPanel, UpdatesPanel } from "../components/HostTools";
import { ReportSheet } from "../../reviews/components/ReportSheet";
import { STATUS_LABEL } from "../options";

const BTN = "flex h-14 items-center justify-between rounded-2xl border border-border bg-surface px-5 text-base font-medium";

/** The control room for one of the host's parties: everything they do on the night starts here. */
export function PartyRoom() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const again = useMutation({
    mutationFn: () => api<PartyOut>(`/host/parties/${id}/duplicate`, { method: "POST" }),
    onSuccess: (copy) => navigate(`/host/p/${copy.id}/edit`),
  });
  const state = useLocation().state as { warnings?: string[]; submitted?: boolean } | null;
  const { data: p, isPending, isError } = useQuery({ queryKey: ["host-party", id], queryFn: () => api<PartyOut>(`/host/parties/${id}`), retry: false });

  if (isPending) return <Skeleton className="mt-6 h-48" />;
  if (isError && !p) return <p className="py-16 text-center text-muted">Party not found.</p>;
  const editable = p.status === "draft" || p.status === "rejected" || p.status === "live";
  const running = p.status === "live";

  return (
    <section className="space-y-5 py-2">
      <div className="space-y-2">
        <Link to="/host" className="text-sm text-muted underline">← Your parties</Link>
        <h1 className="text-3xl leading-tight">{p.title}</h1>
        <p className="text-muted">{formatDateTime(p.start_at)}{p.area_label ? ` · ${p.area_label}` : ""}</p>
        <Chip>{STATUS_LABEL[p.status] ?? p.status}</Chip>
      </div>
      {state?.submitted && <p role="status" className="rounded-xl border border-border p-3 text-sm">{p.status === "live" ? "Your party is live." : "Submitted. Our team will review it soon."}</p>}
      {state?.warnings?.map((w) => <p key={w} role="status" className="rounded-xl border border-warning p-3 text-sm text-warning">{w}</p>)}
      <nav className="space-y-3" aria-label="Party actions">
        {editable && <Link to={`/host/p/${id}/edit`} className={BTN}>{running ? "Edit details" : "Edit listing"} <span aria-hidden>→</span></Link>}
        {(running || p.status === "completed") && <Link to={`/host/p/${id}/guests`} className={BTN}>Guests <span aria-hidden>→</span></Link>}
        {running && <Link to={`/host/p/${id}/scan`} className={BTN}>Scan tickets <span aria-hidden>→</span></Link>}
        {(running || p.status === "completed") && <Link to={`/host/p/${id}/review`} className={BTN}>Rate your guests <span aria-hidden>→</span></Link>}
      </nav>
      {p.status !== "draft" && (
        <div className="space-y-1">
          <button type="button" onClick={() => again.mutate()} disabled={again.isPending} className={`${BTN} w-full disabled:opacity-60`}>
            <span className="flex items-center gap-2"><Copy aria-hidden className="size-4" />{again.isPending ? "Copying…" : "Host this again"}</span> <span aria-hidden>→</span>
          </button>
          {again.isError && <p role="alert" className="text-sm text-danger">{again.error instanceof ApiError ? again.error.message : "Could not copy this party."}</p>}
          <p className="text-xs text-muted">Makes a new draft with the same details, tickets, address and photos. You choose the new date.</p>
        </div>
      )}
      {running && <Insights partyId={id} />}
      {running && <DoorStaff partyId={id} />}
      {running && p.slug && <ShareParty slug={p.slug} title={p.title} />}
      {running && <UpdatesPanel partyId={id} />}
      {running && <TeamPanel partyId={id} />}
      {(running || p.status === "completed") && p.start_at && <RepeatPanel partyId={id} />}
      {/* kept mounted once cancelled, so the result ("3 guests refunded", strikes) stays on screen */}
      {(running || p.status === "in_review" || p.status === "cancelled") && <CancelPanel partyId={id} status={p.status} />}
      {p.status === "cancelled" && <p className="rounded-xl border border-border p-3 text-sm text-muted">This party was cancelled{p.cancel_reason ? `: ${p.cancel_reason}` : "."}</p>}
      {p.status === "completed" && <MemoriesSection partyId={id} canPost canModerate />}
      {(running || p.status === "completed") && <ReportSheet partyId={id} label="Report a problem with this party" />}
      {p.status === "in_review" && <p className="rounded-xl border border-border p-3 text-sm text-muted">Our team is reviewing this listing. You will be able to manage guests once it is live.</p>}
    </section>
  );
}
