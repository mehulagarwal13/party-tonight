import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ScanLine, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { StaffInvite } from "../../../lib/types";

/** Parties a host asked me to help with at the door. */
export function HelpingPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["cohosting"], queryFn: () => api<StaffInvite[]>("/me/cohosting") });
  const answer = useMutation({
    mutationFn: ({ id, yes }: { id: string; yes: boolean }) => api(`/me/cohosting/${id}/${yes ? "accept" : "decline"}`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["cohosting"] }),
  });
  return (
    <section className="mx-auto max-w-xl space-y-5 py-2">
      <Link to="/me" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Profile</Link>
      <h1 className="text-3xl md:text-4xl">Parties you help with</h1>
      <p className="text-sm text-muted">When a host adds you to their door team, you can see the guest list and check people in. You cannot change the party or see money.</p>
      {q.isPending && <Skeleton className="h-24" />}
      {q.data?.length === 0 && <p className="py-10 text-center text-muted">Nothing here yet.</p>}
      <ul className="space-y-3">
        {q.data?.map((s) => (
          <li key={s.party_id} className="space-y-3 rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
            <div><p className="font-serif text-xl">{s.title}</p><p className="text-sm text-muted">{formatDateTime(s.start_at)}{s.area_label ? ` · ${s.area_label}` : ""} · host {s.host_first_name}</p></div>
            {s.accepted ? (
              <div className="grid grid-cols-2 gap-3">
                <Link to={`/host/p/${s.party_id}/guests`} className="inline-flex h-11 items-center justify-center gap-2 rounded-2xl border border-border-strong/40 text-sm font-medium"><Users aria-hidden className="size-4" />Guest list</Link>
                <Link to={`/host/p/${s.party_id}/scan`} className="inline-flex h-11 items-center justify-center gap-2 rounded-2xl bg-accent text-sm font-medium text-on-accent"><ScanLine aria-hidden className="size-4" />Check in</Link>
              </div>
            ) : (
              <div className="flex gap-3">
                <Button variant="outline" onClick={() => answer.mutate({ id: s.party_id, yes: false })}>Decline</Button>
                <Button full loading={answer.isPending} onClick={() => answer.mutate({ id: s.party_id, yes: true })}>Accept</Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {answer.isError && <p role="alert" className="text-sm text-danger">{answer.error instanceof ApiError ? answer.error.message : "Something went wrong."}</p>}
    </section>
  );
}
