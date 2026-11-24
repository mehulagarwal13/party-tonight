import type { FieldValues, UseFormSetError } from "react-hook-form";
import { ApiError } from "../../lib/api";
import type { PartyOut } from "../../lib/types";

/** Runs a save and shows server-side field errors on the form. */
export function useStepSave<T extends FieldValues>(setError: UseFormSetError<T>, call: (v: T) => Promise<PartyOut>) {
  return async (values: T, onOk: (p: PartyOut) => void) => {
    try {
      onOk(await call(values));
    } catch (e) {
      if (!(e instanceof ApiError)) return setError("root", { message: "Could not reach the server. Try again." });
      const fields = Object.entries(e.fields ?? {});
      fields.forEach(([name, message]) => setError(name as never, { message }));
      if (fields.length === 0) setError("root", { message: e.message });
    }
  };
}
