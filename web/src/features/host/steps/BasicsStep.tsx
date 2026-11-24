import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { Textarea } from "../../../components/ui/Textarea";
import { api } from "../../../lib/api";
import { fromLocalInput, toLocalInput } from "../../../lib/datetime";
import type { PartyOut } from "../../../lib/types";
import { TYPE_OPTIONS } from "../options";
import { useStepSave } from "../useStepSave";

const schema = z.object({
  title: z.string().trim().min(1, "Give your party a name").max(60, "At most 60 characters"),
  type: z.string().min(1, "Choose a party type"),
  start_at: z.string().min(1, "Choose a start time"),
  end_at: z.string().min(1, "Choose an end time"),
  capacity: z.number({ error: "Enter how many guests" }).int().min(5, "At least 5 guests").max(150, "At most 150 guests"),
  description: z.string().max(1000, "At most 1000 characters"),
});
type Values = z.infer<typeof schema>;

export function BasicsStep({ party, onSaved }: { party?: PartyOut; onSaved: (p: PartyOut, next?: number) => void }) {
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    values: party
      ? {
          title: party.title,
          type: party.type ?? "",
          start_at: toLocalInput(party.start_at),
          end_at: toLocalInput(party.end_at),
          capacity: party.capacity ?? (undefined as unknown as number),
          description: party.description,
        }
      : undefined,
  });
  const save = useStepSave<Values>(setError, (v) =>
    api<PartyOut>(party ? `/host/parties/${party.id}` : "/host/parties", {
      method: party ? "PATCH" : "POST",
      body: JSON.stringify({ ...v, start_at: fromLocalInput(v.start_at), end_at: fromLocalInput(v.end_at) }),
    }),
  );
  const { errors, isSubmitting } = formState;

  return (
    <form onSubmit={handleSubmit((v) => save(v, (p) => onSaved(p, 2)))} className="space-y-4" noValidate>
      <Input label="Party name" maxLength={60} placeholder="Lo-fi & board games night" error={errors.title?.message} {...register("title")} />
      <Select label="Party type" options={TYPE_OPTIONS} placeholder="Choose…" error={errors.type?.message} {...register("type")} />
      <Input label="Starts" type="datetime-local" error={errors.start_at?.message} {...register("start_at")} />
      <Input label="Ends" type="datetime-local" error={errors.end_at?.message} {...register("end_at")} />
      <Input label="How many guests?" type="number" inputMode="numeric" min={5} max={150} error={errors.capacity?.message} {...register("capacity", { valueAsNumber: true })} />
      <Textarea label="What should guests expect?" maxLength={1000} error={errors.description?.message} {...register("description")} />
      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <Button type="submit" full loading={isSubmitting}>Save and continue</Button>
    </form>
  );
}
