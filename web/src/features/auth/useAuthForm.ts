import { useNavigate, useSearchParams } from "react-router-dom";
import type { FieldValues, UseFormSetError } from "react-hook-form";
import { useT } from "../../i18n";
import { ApiError } from "../../lib/api";

/** Where to go after signing in, and how to show server errors on the form. */
export function useAuthForm<T extends FieldValues>(setError: UseFormSetError<T>, after?: string) {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next");
  const dest = next && /^\/(?![/\\])/.test(next) ? next : "/"; // only paths on this site: no open redirects

  async function run(action: () => Promise<void>) {
    try {
      await action();
      navigate(after ?? dest, { replace: true });
    } catch (e) {
      if (!(e instanceof ApiError)) return setError("root", { message: t("err.server") });
      const fields = Object.entries(e.fields ?? {});
      fields.forEach(([name, message]) => setError(name as never, { message }));
      setError("root", { message: e.message }); // always shown, even if no field matches
    }
  }
  return run;
}
