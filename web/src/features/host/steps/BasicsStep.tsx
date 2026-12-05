import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { api } from "../../../lib/api";
import { fromLocalInput, toLocalInput } from "../../../lib/datetime";
import type { PartyOut } from "../../../lib/types";
import { StepFooter } from "../components/StepFooter";
import { TYPE_OPTIONS } from "../options";
import { useAutosave } from "../useAutosave";
import { useAdvance } from "../useAdvance";
import { useStepSave } from "../useStepSave";
import { isLocked, type StepProps } from "./types";

const schema = z.object({
  title: z.string().trim().min(1, "Give your party a name").max(60, "At most 60 characters"),
  type: z.string().min(1, "Choose a party type"),
  start_at: z.string().min(1, "Choose a start time"),
  end_at: z.string().min(1, "Choose an end time"),
}).superRefine((v, ctx) => {
  const start = v.start_at ? new Date(v.start_at).getTime() : NaN;
  const end = v.end_at ? new Date(v.end_at).getTime() : NaN;
  if (start <= Date.now()) ctx.addIssue({ code: "custom", path: ["start_at"], message: "The start time must be in the future" });
  if (end <= start) ctx.addIssue({ code: "custom", path: ["end_at"], message: "The end must be after the start" });
});
type Values = z.infer<typeof schema>;

export function BasicsStep({ party, onSaved }: StepProps) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: party?.title ?? "", type: party?.type ?? "", start_at: toLocalInput(party?.start_at), end_at: toLocalInput(party?.end_at) },
  });
  const { register, handleSubmit, setError, formState } = form;
  const call = (v: Values) =>
    api<PartyOut>(party ? `/host/parties/${party.id}` : "/host/parties", {
      method: party ? "PATCH" : "POST",
      body: JSON.stringify({ ...v, start_at: fromLocalInput(v.start_at), end_at: fromLocalInput(v.end_at) }),
    });
  const save = useStepSave<Values>(setError, call);
  const { problems, advance } = useAdvance(1, party, onSaved, setError);
  // A brand-new party is created by the first Continue; after that every step autosaves.
  const saved = useAutosave(form, schema, async (v) => onSaved(await call(v)), !!party);
  const { errors, isSubmitting } = formState;
  const lock = (f: string) => isLocked(party, f);

  return (
    <form onSubmit={handleSubmit((v) => save(v, advance))} className="space-y-4" noValidate>
      <Input label="Party name" maxLength={60} placeholder="Lo-fi & board games night" disabled={lock("title")} error={errors.title?.message} {...register("title")} />
      <Select label="Party type" options={TYPE_OPTIONS} placeholder="Choose…" disabled={lock("type")} error={errors.type?.message} {...register("type")} />
      <Input label="Starts" type="datetime-local" disabled={lock("start_at")} error={errors.start_at?.message} {...register("start_at")} />
      <Input label="Ends" type="datetime-local" disabled={lock("end_at")} error={errors.end_at?.message} {...register("end_at")} />
      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <StepFooter problems={problems} loading={isSubmitting} saveState={saved} />
    </form>
  );
}
