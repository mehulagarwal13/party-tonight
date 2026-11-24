import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";
import { formatPrice, rupeesToPaise } from "../../../lib/money";
import type { PartyOut } from "../../../lib/types";
import { FIELD_STEP } from "../options";

const API_URL = import.meta.env.VITE_API_URL ?? "";

type Props = { party: PartyOut; onSaved: (p: PartyOut) => void; onBack: () => void; onFix: (step: number) => void };

export function TicketsStep({ party, onSaved, onBack, onFix }: Props) {
  const navigate = useNavigate();
  const [tier, setTier] = useState({ name: "", price: "", quantity: "" });
  const [tierError, setTierError] = useState<string | null>(null);
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Any successful edit may have fixed what the last submit complained about, so drop that list.
  const saved = (p: PartyOut) => {
    setProblems({});
    onSaved(p);
  };

  const call = (path: string, init?: RequestInit) => api<PartyOut>(`/host/parties/${party.id}${path}`, init);
  const fail = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

  const addTier = useMutation({
    mutationFn: () => {
      const price = Number(tier.price || 0);
      const quantity = Number(tier.quantity);
      if (!tier.name.trim() || !Number.isInteger(quantity) || quantity < 1 || !(price >= 0)) throw new ApiError(0, "client", "Enter a name, a price (0 for free) and a quantity.");
      return call("/tiers", { method: "POST", body: JSON.stringify({ name: tier.name.trim(), price_paise: rupeesToPaise(price), quantity }) });
    },
    onSuccess: (p) => { setTier({ name: "", price: "", quantity: "" }); setTierError(null); saved(p); },
    onError: (e) => setTierError(fail(e)),
  });
  const removeTier = useMutation({ mutationFn: (id: string) => call(`/tiers/${id}`, { method: "DELETE" }), onSuccess: saved, onError: (e) => setTierError(fail(e)) });

  const addPhotos = useMutation({
    mutationFn: async (files: File[]) => {
      let latest: PartyOut | undefined;
      for (const file of files) {
        const body = new FormData();
        body.append("file", file);
        latest = await call("/photos", { method: "POST", body });
      }
      return latest!;
    },
    onSuccess: (p) => { setUploadError(null); saved(p); },
    onError: (e) => setUploadError(fail(e)),
  });
  const removePhoto = useMutation({ mutationFn: (id: string) => call(`/photos/${id}`, { method: "DELETE" }), onSuccess: saved, onError: (e) => setUploadError(fail(e)) });

  const submit = useMutation({
    mutationFn: () => call("/submit", { method: "POST" }),
    onSuccess: (p) => { onSaved(p); navigate("/host", { replace: true }); },
    onError: (e) => setProblems(e instanceof ApiError && e.fields ? e.fields : { form: fail(e) }),
  });

  const total = party.tiers.reduce((n, t) => n + t.quantity, 0);

  return (
    <div className="space-y-6">
      <section className="space-y-3">
        <h2 className="text-xl">Tickets</h2>
        <ul className="space-y-2">
          {party.tiers.map((t) => (
            <li key={t.id}>
              <Card className="flex items-center justify-between !p-3">
                <div>
                  <p className="font-medium">{t.name}</p>
                  <p className="text-sm text-muted">{formatPrice(t.price_paise)} · {t.quantity} seats</p>
                </div>
                <Button variant="ghost" onClick={() => removeTier.mutate(t.id)} aria-label={`Remove ${t.name}`}>Remove</Button>
              </Card>
            </li>
          ))}
        </ul>
        {party.capacity ? <p className="text-sm text-muted">{total} of {party.capacity} seats allocated</p> : null}
        <div className="space-y-3 rounded-2xl border border-border p-4">
          <Input label="Ticket name" placeholder="Early bird" value={tier.name} onChange={(e) => setTier({ ...tier, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Price (₹, 0 = free)" type="number" inputMode="decimal" min={0} value={tier.price} onChange={(e) => setTier({ ...tier, price: e.target.value })} />
            <Input label="Seats" type="number" inputMode="numeric" min={1} value={tier.quantity} onChange={(e) => setTier({ ...tier, quantity: e.target.value })} />
          </div>
          {tierError && <p role="alert" className="text-sm text-danger">{tierError}</p>}
          <Button variant="outline" full loading={addTier.isPending} onClick={() => addTier.mutate()}>Add ticket type</Button>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl">Photos <span className="text-sm text-muted">({party.photos.length}/8)</span></h2>
        <p className="text-sm text-muted">Real photos of the space or past parties. No stock images.</p>
        <ul className="grid grid-cols-3 gap-2">
          {party.photos.map((p) => (
            <li key={p.id} className="relative">
              <img src={`${API_URL}${p.url}`} alt="" className="aspect-square w-full rounded-xl border border-border object-cover" />
              <button type="button" aria-label="Remove photo" onClick={() => removePhoto.mutate(p.id)} className="absolute right-1 top-1 h-8 w-8 rounded-full bg-surface text-text">×</button>
            </li>
          ))}
        </ul>
        <label className="inline-flex h-12 cursor-pointer items-center rounded-xl border border-border bg-surface px-5">
          {addPhotos.isPending ? "Uploading…" : "Add photos"}
          <input type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => { const files = Array.from(e.target.files ?? []); e.target.value = ""; if (files.length) addPhotos.mutate(files); }} />
        </label>
        {uploadError && <p role="alert" className="text-sm text-danger">{uploadError}</p>}
      </section>

      {Object.keys(problems).length > 0 && (
        <div role="alert" className="space-y-2 rounded-xl border border-danger p-4 text-sm">
          <p className="font-medium text-danger">Fix these before submitting:</p>
          <ul className="space-y-1">
            {Object.entries(problems).map(([field, message]) => {
              const meta = FIELD_STEP[field];
              return (
                <li key={field}>
                  {meta ? <button type="button" className="underline" onClick={() => onFix(meta.step)}>{meta.label}</button> : null}
                  {meta ? ": " : ""}{message}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={onBack}>Back</Button>
        <Button full loading={submit.isPending} onClick={() => { setProblems({}); submit.mutate(); }}>Submit for review</Button>
      </div>
      <p className="text-center text-sm text-muted">First-time hosts are reviewed by our team before going live.</p>
    </div>
  );
}
