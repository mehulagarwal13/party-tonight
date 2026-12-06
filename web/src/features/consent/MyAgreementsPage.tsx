import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Printer } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../components/ui/Button";
import { Skeleton } from "../../components/ui/Skeleton";
import { api, apiBlobUrl, ApiError } from "../../lib/api";
import type { ConsentRecord } from "./types";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });

function Agreement({ a }: { a: ConsentRecord }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const print = async () => {
    const tab = window.open("", "_blank"); // opened first: browsers block a window opened after a wait
    setBusy(true);
    setError(null);
    try {
      const url = await apiBlobUrl(`/me/consents/${a.id}/document`);
      if (tab) tab.location.href = url;
      else window.location.href = url;
    } catch (e) {
      tab?.close();
      setError(e instanceof ApiError ? e.message : "Could not open the agreement.");
    }
    setBusy(false);
  };
  return (
    <li className="space-y-2 rounded-2xl border border-border bg-surface p-4">
      <p className="font-medium">{a.title}</p>
      {a.party_title && <p className="text-sm">{a.party_title}</p>}
      <p className="text-sm text-muted">Signed {when(a.accepted_at)} as {a.signed_name} · version {a.version}</p>
      <details className="text-sm">
        <summary className="inline-flex min-h-11 cursor-pointer items-center underline">Read what you signed</summary>
        <pre className="mt-2 max-h-96 overflow-y-auto whitespace-pre-wrap rounded-xl bg-background p-3 font-sans text-[13px] leading-relaxed">{a.text}</pre>
        <p className="mt-2 break-all text-xs text-muted">Fingerprint (SHA-256): {a.sha256}</p>
      </details>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button variant="outline" className="h-11 text-sm" loading={busy} onClick={() => void print()}><Printer aria-hidden className="size-4" />Print or save as PDF</Button>
    </li>
  );
}

/** Everything I signed, newest first, with the exact words I saw. */
export function MyAgreementsPage() {
  const q = useQuery({ queryKey: ["consents"], queryFn: () => api<ConsentRecord[]>("/me/consents") });
  return (
    <section className="space-y-4 py-4">
      <Link to="/me" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Profile</Link>
      <h1 className="text-3xl">My agreements</h1>
      <p className="text-sm text-muted">Every consent and waiver you have signed on Project Party, with the exact words you saw at the time.</p>
      {q.isPending && <div className="space-y-3" aria-busy="true"><Skeleton className="h-28" /><Skeleton className="h-28" /></div>}
      {q.isError && <p role="alert" className="py-8 text-center text-danger">Could not load your agreements. <button className="underline" onClick={() => void q.refetch()}>Try again</button></p>}
      {q.data?.length === 0 && <p className="py-8 text-center text-muted">You have not signed anything yet.</p>}
      <ul className="space-y-3">{q.data?.map((a) => <Agreement key={a.id} a={a} />)}</ul>
    </section>
  );
}
