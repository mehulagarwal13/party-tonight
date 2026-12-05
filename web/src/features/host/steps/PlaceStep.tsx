import { zodResolver } from "@hookform/resolvers/zod";
import { LocateFixed } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Textarea } from "../../../components/ui/Textarea";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { PartyOut } from "../../../lib/types";
import { StepFooter } from "../components/StepFooter";
import { VENUE_OPTIONS } from "../options";
import { useAutosave } from "../useAutosave";
import { useAdvance } from "../useAdvance";
import { useStepSave } from "../useStepSave";
import { isLocked, type StepProps } from "./types";

const schema = z.object({
  venue_type: z.string().min(1, "Choose a venue type"),
  area_label: z.string().trim().min(1, "Enter the area, e.g. Hauz Khas, South Delhi").max(80),
  full_address: z.string().trim().min(1, "Enter the full address").max(300),
  address_notes: z.string().max(300),
});
type Values = z.infer<typeof schema>;

/** Lets "near me" search find this party. Only a rounded point is kept, and guests only ever see whole kilometres. */
function UseMyLocation({ party, onSaved }: { party: PartyOut; onSaved: StepProps["onSaved"] }) {
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">(party.lat != null ? "done" : "idle");
  const [message, setMessage] = useState("");
  const go = () => {
    setState("busy");
    navigator.geolocation?.getCurrentPosition(
      (pos) => {
        const body = { lat: Number(pos.coords.latitude.toFixed(3)), lng: Number(pos.coords.longitude.toFixed(3)) };
        api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify(body) })
          .then((p) => { onSaved(p); setState("done"); })
          .catch((e) => { setMessage(e instanceof ApiError ? e.message : "Could not save."); setState("error"); });
      },
      () => { setMessage("Allow location in your browser, then try again."); setState("error"); },
      { timeout: 10000 },
    );
  };
  return (
    <div className="space-y-2">
      <Button type="button" variant="outline" loading={state === "busy"} onClick={go}><LocateFixed aria-hidden className="size-4" />{state === "done" ? "Update my location" : "Use my location for “near me” search"}</Button>
      <p className="text-xs text-muted">{state === "done" ? "Saved. Guests searching nearby can find this party; they only see whole kilometres, never the spot." : "Optional. Do this while you are at the venue."}</p>
      {state === "error" && <p role="alert" className="text-sm text-danger">{message}</p>}
    </div>
  );
}

export function PlaceStep({ party, onSaved, goTo }: StepProps & { party: PartyOut }) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { venue_type: party.venue_type ?? "", area_label: party.area_label ?? "", full_address: party.full_address, address_notes: party.address_notes },
  });
  const { register, handleSubmit, setError, formState } = form;
  const call = (v: Values) => api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify(v) });
  const save = useStepSave<Values>(setError, call);
  const { problems, advance } = useAdvance(3, party, onSaved, setError);
  const saved = useAutosave(form, schema, async (v) => onSaved(await call(v)), true);
  const { errors, isSubmitting } = formState;
  const lock = (f: string) => isLocked(party, f);

  return (
    <form onSubmit={handleSubmit((v) => save(v, advance))} className="space-y-4" noValidate>
      <Select label="Venue type" options={VENUE_OPTIONS} placeholder="Choose…" disabled={lock("venue_type")} error={errors.venue_type?.message} {...register("venue_type")} />
      <Input label="Area (shown publicly)" placeholder="Hauz Khas, South Delhi" disabled={lock("area_label")} error={errors.area_label?.message} {...register("area_label")} />
      <UseMyLocation party={party} onSaved={onSaved} />
      <div className="space-y-4 rounded-2xl border border-border p-4">
        <p className="text-sm text-muted">The exact address is private. Only guests with a confirmed booking can see it.</p>
        <Input label="Full address" autoComplete="street-address" disabled={lock("full_address")} error={errors.full_address?.message} {...register("full_address")} />
        <Textarea label="Notes for confirmed guests" rows={2} hint="Floor, gate, landmarks, parking" error={errors.address_notes?.message} {...register("address_notes")} />
      </div>
      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <StepFooter onBack={() => goTo(2)} problems={problems} loading={isSubmitting} saveState={saved} />
    </form>
  );
}
