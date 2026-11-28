import { useEffect, useRef, useState } from "react";
import { useWatch, type FieldValues, type UseFormReturn } from "react-hook-form";
import type { ZodType } from "zod";

export type SaveState = "idle" | "saving" | "saved" | "error";

/**
 * Saves a step's form shortly after the host stops typing, but only when the values are valid for
 * that step (so a half-typed date is never sent). Returns the state for a "Saved" indicator.
 */
export function useAutosave<T extends FieldValues>(
  form: UseFormReturn<T>,
  schema: ZodType,
  save: (values: T) => Promise<unknown>,
  enabled: boolean,
  delayMs = 1200,
): SaveState {
  const [state, setState] = useState<SaveState>("idle");
  const latestSave = useRef(save);
  useEffect(() => {
    latestSave.current = save; // always call the newest save without restarting the timer
  });
  const snapshot = JSON.stringify(useWatch({ control: form.control }));
  const { isDirty } = form.formState;

  useEffect(() => {
    if (!enabled || !isDirty) return;
    const timer = setTimeout(async () => {
      const values = form.getValues();
      if (!schema.safeParse(values).success) return;
      setState("saving");
      try {
        await latestSave.current(values);
        // The saved values become the baseline, unless the host kept typing during the save: then
        // the form keeps their newer text and the next change saves it.
        if (JSON.stringify(form.getValues()) === JSON.stringify(values)) form.reset(values);
        setState("saved");
      } catch {
        setState("error");
      }
    }, delayMs);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot, enabled, isDirty]);

  return state;
}

export const saveLabel = (s: SaveState): string =>
  s === "saving" ? "Saving…" : s === "saved" ? "Saved ✓" : s === "error" ? "Could not save. We will retry when you continue." : "";
