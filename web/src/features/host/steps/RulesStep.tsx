import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Input } from "../../../components/ui/Input";
import { Select } from "../../../components/ui/Select";
import { api } from "../../../lib/api";
import type { PartyOut } from "../../../lib/types";
import { StepFooter } from "../components/StepFooter";
import { POLICY_TEXT } from "../../feed/format";
import { ALCOHOL_OPTIONS, CANCELLATION_OPTIONS, FOOD_OPTIONS, MIN_AGE_FOR, RULE_SUGGESTIONS } from "../options";
import { useAutosave } from "../useAutosave";
import { useAdvance } from "../useAdvance";
import { useStepSave } from "../useStepSave";
import { isLocked, type StepProps } from "./types";

const schema = z.object({
  alcohol_policy: z.string().min(1),
  food: z.string().min(1),
  dress_code: z.string().max(100, "At most 100 characters"),
  cancellation_policy: z.string().min(1),
  rules: z.array(z.string().max(120)).max(10, "At most 10 rules"),
});
type Values = z.infer<typeof schema>;

export function RulesStep({ party, onSaved, goTo }: StepProps & { party: PartyOut }) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { alcohol_policy: party.alcohol_policy, food: party.food, dress_code: party.dress_code ?? "", cancellation_policy: party.cancellation_policy, rules: party.rules },
  });
  const { register, handleSubmit, setError, setValue, control, formState } = form;
  const [custom, setCustom] = useState("");
  const rules = useWatch({ control, name: "rules" });
  const alcohol = useWatch({ control, name: "alcohol_policy" });
  const policy = useWatch({ control, name: "cancellation_policy" });
  const lock = (f: string) => isLocked(party, f);

  // Choosing alcohol raises the minimum age to what the rules require, so the host cannot forget.
  const needed = MIN_AGE_FOR[alcohol] ?? 18;
  const bump = !lock("min_age") && party.min_age < needed;
  const call = (v: Values) =>
    api<PartyOut>(`/host/parties/${party.id}`, { method: "PATCH", body: JSON.stringify({ ...v, dress_code: v.dress_code || null, ...(bump ? { min_age: needed } : {}) }) });
  const save = useStepSave<Values>(setError, call);
  const { problems, advance } = useAdvance(5, party, onSaved, setError);
  const saved = useAutosave(form, schema, async (v) => onSaved(await call(v)), true);
  const { errors, isSubmitting } = formState;

  const toggle = (r: string) => setValue("rules", rules.includes(r) ? rules.filter((x) => x !== r) : [...rules, r].slice(0, 10), { shouldDirty: true });
  const addCustom = () => {
    const text = custom.trim();
    if (text && !rules.includes(text)) setValue("rules", [...rules, text].slice(0, 10), { shouldDirty: true });
    setCustom("");
  };

  return (
    <form onSubmit={handleSubmit((v) => save(v, advance))} className="space-y-5" noValidate>
      <Select label="Alcohol" options={ALCOHOL_OPTIONS} disabled={lock("alcohol_policy")} {...register("alcohol_policy")} />
      {bump && <p className="rounded-xl border border-border p-3 text-sm text-muted">Guests must be {needed}+ for this alcohol policy. We will set the minimum age to {needed}.</p>}
      <Select label="Food" options={FOOD_OPTIONS} disabled={lock("food")} {...register("food")} />
      <Input label="Dress code (optional)" maxLength={100} error={errors.dress_code?.message} {...register("dress_code")} />

      <section className="space-y-2">
        <h2 className="text-xl">House rules</h2>
        <div className="flex flex-wrap gap-2">
          {[...RULE_SUGGESTIONS, ...rules.filter((r) => !RULE_SUGGESTIONS.includes(r))].map((r) => <FilterChip key={r} label={r} active={rules.includes(r)} onClick={() => toggle(r)} />)}
        </div>
        <div className="flex gap-2">
          <input aria-label="Add your own rule" value={custom} onChange={(e) => setCustom(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addCustom(); } }} maxLength={120} placeholder="Add your own rule" className="h-12 min-w-0 flex-1 rounded-xl border border-border bg-surface px-4 text-base outline-none focus:border-primary" />
          <Button type="button" variant="outline" onClick={addCustom}>Add</Button>
        </div>
        {errors.rules && <p role="alert" className="text-sm text-danger">{errors.rules.message}</p>}
      </section>

      <section className="space-y-2">
        <Select label="Cancellation policy" options={CANCELLATION_OPTIONS} disabled={lock("cancellation_policy")} {...register("cancellation_policy")} />
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted">{POLICY_TEXT[policy]?.lines.map((l) => <li key={l}>{l}</li>)}</ul>
        <p className="text-sm text-muted">The platform fee is not refunded if a guest cancels. If you cancel, every guest gets everything back.</p>
      </section>

      {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
      <StepFooter onBack={() => goTo(4)} problems={problems} loading={isSubmitting} saveState={saved} />
    </form>
  );
}
