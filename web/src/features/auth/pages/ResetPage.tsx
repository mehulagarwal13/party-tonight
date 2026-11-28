import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";

/** Choose a new password with the link from the email. */
export function ResetPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const reset = useMutation({
    mutationFn: () => api("/auth/password/reset", { method: "POST", body: JSON.stringify({ token, password }) }),
    onError: (e) => setError(e instanceof ApiError ? (Object.values(e.fields ?? {})[0] ?? e.message) : "Could not reach the server. Try again."),
  });
  if (reset.isSuccess) {
    return (
      <section className="mx-auto max-w-md space-y-4 py-8">
        <h1 className="text-3xl">Password changed</h1>
        <p role="status">You have been signed out everywhere. Sign in with your new password.</p>
        <Link to="/login"><Button full>Sign in</Button></Link>
      </section>
    );
  }
  return (
    <section className="mx-auto max-w-md space-y-6 py-8">
      <h1 className="text-3xl">Choose a new password</h1>
      {!token ? (
        <p role="alert" className="text-danger">This link is not complete. <Link to="/forgot-password" className="underline">Ask for a new one</Link>.</p>
      ) : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setError(null); reset.mutate(); }} noValidate>
          <Input label="New password" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <p className="text-sm text-muted">At least 8 characters.</p>
          {error && <p role="alert" className="text-sm text-danger">{error} <Link to="/forgot-password" className="underline">Ask for a new link</Link></p>}
          <Button type="submit" full loading={reset.isPending} disabled={password.length < 8}>Change password</Button>
        </form>
      )}
    </section>
  );
}
