import { useState } from "react";
import type { FieldValues, UseFormSetError } from "react-hook-form";
import type { PartyOut } from "../../lib/types";
import { stepProblems, type Problem } from "./required";

/**
 * "Save and continue" for one step. The step is saved, then checked against what the server will
 * require. If anything is missing the host stays here, the missing items are listed in an alert
 * and marked on their fields, and the list updates by itself as the host fixes them.
 */
export function useAdvance<T extends FieldValues>(
  step: number,
  party: PartyOut | undefined,
  onSaved: (p: PartyOut, next?: number) => void,
  setError: UseFormSetError<T>,
): { problems: Problem[]; advance: (saved: PartyOut) => void } {
  const [tried, setTried] = useState(false);
  const advance = (saved: PartyOut) => {
    const missing = stepProblems(step, saved);
    if (missing.length === 0) return onSaved(saved, step + 1);
    setTried(true);
    onSaved(saved); // keep what was typed, but stay on this step
    for (const m of missing) setError(m.field as never, { message: m.message });
  };
  return { problems: tried && party ? stepProblems(step, party) : [], advance };
}
