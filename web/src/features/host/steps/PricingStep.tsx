import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "../../../components/ui/Button";
import { Card } from "../../../components/ui/Card";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice, rupeesToPaise } from "../../../lib/money";
import type { PartyOut } from "../../../lib/types";
import { StepFooter } from "../components/StepFooter";
import { BOOKING_MODE_OPTIONS, GENDER_MODE_OPTIONS, MIN_AGE_OPTIONS } from "../options";
import { useAutosave } from "../useAutosave";
import { useAdvance } from "../useAdvance";
import { useStepSave } from "../useStepSave";
import { isLocked, type StepProps } from "./types";

const schema = z.object({
  capacity: z.number({ error: "Enter how many guests" }).int().min(5, "At least 5 guests").max(150, "At most 150 guests"),
  booking_mode: z.string().min(1),
  gender_mode: z.string().min(1),
  min_age: z.string().min(1),
});
type Values = z.infer<typeof schema>;

export function PricingStep({ party, onSaved, goTo }: StepProps & { party: PartyOut }) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { capacity: party.capacity ?? (undefined as unknown as number), booking_mode: party.booking_mode, gender_mode: party.gender_mode, min_age: String(party.min_age) },
  });
  const { register, handleSubmit, setError, formState } = form;
  const call = (v: Values) => api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify({ ...v, min_age: Number(v.min_age) }) });
  const save = useStepSave<Values>(setError, call);
  const { problems, advance } = useAdvance(4, party, onSaved, setError);
  const saved = useAutosave(form, schema, async (v) => onSaved(await call(v)), true);
  const { errors, isSubmitting } = formState;
  const lock = (f: string) => isLocked(party, f);

  const [tier, setTier] = useState({ name: "", price: "", quantity: "", ends: "" });
  const [tierError, setTierError] = useState<string | null>(null);
  const fail = (e: unknown) => setTierError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
  const addTier = useMutation({
    mutationFn: () => {
      const price = Number(tier.price || 0);
      const quantity = Number(tier.quantity);
      if (!tier.name.trim() || !Number.isInteger(quantity) || quantity < 1 || !(price >= 0)) throw new ApiError(0, "client", "Enter a name, a price (0 for free) and a quantity.");
      return api<PartyOut>(`/host/parties/${party.id}/tiers`, { method: "POST", body: JSON.stringify({ name: tier.name.trim(), price_paise: rupeesToPaise(price), quantity, sale_ends_at: tier.ends ? new Date(tier.ends).toISOString() : null }) });
    },
    onSuccess: (p) => { setTier({ name: "", price: "", quantity: "", ends: "" }); setTierError(null); onSaved(p); },
    onError: fail,
  });
  const removeTier = useMutation({
    mutationFn: (id: string) => api<PartyOut>(`/host/parties/${party.id}/tiers/${id}`, { method: "DELETE" }),
    onSuccess: (p) => { setTierError(null); onSaved(p); },
    onError: fail,
  });
  const total = party.tiers.reduce((n, t) => n + t.quantity, 0);

  return (
    <form onSubmit={handleSubmit((v) => save(v, advance))} className="space-y-6" noValidate>
      <div className="space-y-4">
        <Input label="How many guests?" type="number" inputMode="numeric" min={5} max={150} error={errors.capacity?.message} {...register("capacity", { valueAsNumber: true })} />
        <Select label="How do guests join?" options={BOOKING_MODE_OPTIONS} disabled={lock("booking_mode")} {...register("booking_mode")} />
        <Select label="Guest balance" options={GENDER_MODE_OPTIONS} disabled={lock("gender_mode")} {...register("gender_mode")} />
        <Select label="Minimum age" options={MIN_AGE_OPTIONS} disabled={lock("min_age")} {...register("min_age")} />
      </div>

      <section className="space-y-3">
        <h2 className="text-xl">Tickets</h2>
        <ul className="space-y-2">
          {party.tiers.map((t) => (
            <li key={t.id}>
              <Card className="flex items-center justify-between !p-3">
                <div>
                  <p className="font-medium">{t.name}</p>
                  <p className="text-sm text-muted">{formatPrice(t.price_paise)} · {t.quantity} seats{t.sale_ends_at ? ` · until ${formatDateTime(t.sale_ends_at)}` : ""}{t.has_bookings ? " · has bookings" : ""}</p>
                </div>
                <Button type="button" variant="ghost" disabled={t.has_bookings || removeTier.isPending} onClick={() => removeTier.mutate(t.id)} aria-label={`Remove ${t.name}`}>Remove</Button>
              </Card>
            </li>
          ))}
        </ul>
        {party.capacity ? <p className="text-sm text-muted">{total} of {party.capacity} seats allocated</p> : null}
        {problems.filter((p) => p.field === "tiers").map((p) => <p key={p.field} role="alert" className="text-sm text-danger">{p.message}</p>)}
        <div
          className="space-y-3 rounded-2xl border border-border p-4"
          onKeyDown={(e) => {
            if (e.key === "Enter") { e.preventDefault(); if (!addTier.isPending) addTier.mutate(); } // the keyboard's "Go" adds the ticket, it does not submit the step
          }}
        >
          <Input label="Ticket name" placeholder="Early bird" value={tier.name} onChange={(e) => setTier({ ...tier, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Price (₹, 0 = free)" type="number" inputMode="decimal" min={0} value={tier.price} onChange={(e) => setTier({ ...tier, price: e.target.value })} />
            <Input label="Seats" type="number" inputMode="numeric" min={1} value={tier.quantity} onChange={(e) => setTier({ ...tier, quantity: e.target.value })} />
          </div>
          <Input label="Stops selling at (optional)" type="datetime-local" value={tier.ends} onChange={(e) => setTier({ ...tier, ends: e.target.value })} />
          <p className="-mt-1 text-xs text-muted">For an early-bird price: add a cheaper ticket that stops selling before the party, then a regular one.</p>
          {tierError && <p role="alert" className="text-sm text-danger">{tierError}</p>}
          <Button type="button" variant="outline" full loading={addTier.isPending} onClick={() => addTier.mutate()}>Add ticket type</Button>
        </div>
      </section>

      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <StepFooter onBack={() => goTo(3)} problems={problems} loading={isSubmitting} saveState={saved} />
    </form>
  );
}
