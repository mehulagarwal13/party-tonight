import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Textarea } from "../../../components/ui/Textarea";
import { api } from "../../../lib/api";
import type { PartyOut } from "../../../lib/types";
import { VENUE_OPTIONS } from "../options";
import { useStepSave } from "../useStepSave";

const schema = z.object({
  venue_type: z.string().min(1, "Choose a venue type"),
  area_label: z.string().trim().min(1, "Enter the area, e.g. Hauz Khas, South Delhi").max(80),
  full_address: z.string().trim().min(1, "Enter the full address").max(300),
  address_notes: z.string().max(300),
});
type Values = z.infer<typeof schema>;

export function PlaceStep({ party, onSaved, onBack }: { party: PartyOut; onSaved: (p: PartyOut, next?: number) => void; onBack: () => void }) {
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    values: { venue_type: party.venue_type ?? "", area_label: party.area_label ?? "", full_address: party.full_address, address_notes: party.address_notes },
  });
  const save = useStepSave<Values>(setError, (v) => api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify(v) }));
  const { errors, isSubmitting } = formState;

  return (
    <form onSubmit={handleSubmit((v) => save(v, (p) => onSaved(p, 3)))} className="space-y-4" noValidate>
      <Select label="Venue type" options={VENUE_OPTIONS} placeholder="Choose…" error={errors.venue_type?.message} {...register("venue_type")} />
      <Input label="Area (shown publicly)" placeholder="Hauz Khas, South Delhi" error={errors.area_label?.message} {...register("area_label")} />
      <div className="space-y-4 rounded-2xl border border-border p-4">
        <p className="text-sm text-muted">The exact address is private. Only guests with a confirmed booking can see it.</p>
        <Input label="Full address" autoComplete="street-address" error={errors.full_address?.message} {...register("full_address")} />
        <Textarea label="Notes for confirmed guests" rows={2} hint="Floor, gate, landmarks, parking" error={errors.address_notes?.message} {...register("address_notes")} />
      </div>
      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={onBack}>Back</Button>
        <Button type="submit" full loading={isSubmitting}>Save and continue</Button>
      </div>
    </form>
  );
}
