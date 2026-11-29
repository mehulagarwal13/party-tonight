import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DoorOpen, Link2 } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import type { ScanPassCreated, ScanPassOut } from "../../../lib/types";

/** Give a friend a link to check guests in from their own phone. It works for this party only. */
export function DoorStaff({ partyId }: { partyId: string }) {
  const qc = useQueryClient();
  const key = ["scan-passes", partyId];
  const list = useQuery({ queryKey: key, queryFn: () => api<ScanPassOut[]>(`/host/parties/${partyId}/scan-passes`), retry: false });
  const [label, setLabel] = useState("");
  const [fresh, setFresh] = useState<{ pass: ScanPassCreated; link: string } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () => api<ScanPassCreated>(`/host/parties/${partyId}/scan-passes`, { method: "POST", body: JSON.stringify({ label }) }),
    onSuccess: (pass) => {
      setFresh({ pass, link: `${window.location.origin}/door/${pass.token}` });
      setLabel("");
      setError(null);
      void qc.invalidateQueries({ queryKey: key });
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/host/parties/${partyId}/scan-passes/${id}`, { method: "DELETE" }),
    onSuccess: (_d, id) => {
      setFresh((f) => (f?.pass.id === id ? null : f)); // a switched-off link must not stay on screen
      void qc.invalidateQueries({ queryKey: key });
    },
  });

  async function send(link: string, who: string) {
    try {
      if (navigator.share) await navigator.share({ title: "Door link", text: `Check guests in at the door (${who})`, url: link });
      else {
        await navigator.clipboard.writeText(link);
        setMessage("Link copied. Send it to them privately.");
      }
    } catch (e) {
      if ((e as { name?: string }).name !== "AbortError") setMessage("Could not share. Copy the link by hand.");
    }
  }

  const active = list.data?.filter((p) => !p.revoked) ?? [];
  return (
    <section className="space-y-3 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60" aria-label="Door staff">
      <div className="flex items-start gap-3">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-border/60"><DoorOpen className="size-5" /></span>
        <div className="leading-tight">
          <p className="font-serif text-xl">Door staff</p>
          <p className="text-sm text-muted">A friend can check guests in from their own phone. No account needed. The link works for this party only, and you can switch it off.</p>
        </div>
      </div>

      {fresh && (
        <div role="status" className="space-y-2 rounded-2xl border border-success/40 bg-success/10 p-3 text-sm">
          <p className="font-medium">Link for {fresh.pass.label}. It is shown only now, so send it before you leave this page.</p>
          <p className="break-all rounded-lg bg-background p-2 font-mono text-xs">{fresh.link}</p>
          <Button variant="outline" className="h-10 px-4 text-sm" onClick={() => void send(fresh.link, fresh.pass.label)}><Link2 aria-hidden className="size-4" />Send it</Button>
        </div>
      )}
      {message && <p role="status" className="text-sm text-muted">{message}</p>}

      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (label.trim().length >= 2) create.mutate(); }}>
        <div className="flex-1"><Input label="Who is it for?" placeholder="Riya at the gate" maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} /></div>
        <Button type="submit" className="mt-[26px]" loading={create.isPending} disabled={label.trim().length < 2}>Make link</Button>
      </form>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}

      {active.length > 0 && (
        <ul className="space-y-2">
          {active.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 rounded-2xl bg-background p-3 text-sm">
              <div className="min-w-0 leading-tight">
                <p className="truncate font-medium">{p.label}</p>
                <p className="text-xs text-muted">{p.uses === 0 ? "Not used yet" : `Used ${p.uses} time${p.uses === 1 ? "" : "s"}${p.last_used_at ? `, last ${formatDateTime(p.last_used_at)}` : ""}`}</p>
              </div>
              <Button variant="ghost" className="h-10 px-4 text-sm text-danger" loading={revoke.isPending && revoke.variables === p.id} onClick={() => revoke.mutate(p.id)}>Switch off</Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
