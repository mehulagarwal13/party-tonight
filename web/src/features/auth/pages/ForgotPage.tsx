import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { api, ApiError } from "../../../lib/api";

/** Ask for a reset link. The answer is the same whether or not the email has an account. */
export function ForgotPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => api("/auth/password/forgot", { method: "POST", body: JSON.stringify({ email: email.trim() }) }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not reach the server. Try again."),
  });
  return (
    <section className="mx-auto max-w-md space-y-6 py-8">
      <h1 className="text-3xl">Reset your password</h1>
      {send.isSuccess ? (
        <p role="status" className="rounded-xl border border-border bg-surface p-4">If that email has an account, we have sent a link. It works for 30 minutes.</p>
      ) : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setError(null); send.mutate(); }} noValidate>
          <Input label="Email" type="email" autoComplete="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button type="submit" full loading={send.isPending} disabled={!email.includes("@")}>Send me a link</Button>
        </form>
      )}
      <p className="text-center text-sm"><Link to="/login" className="inline-block min-h-11 py-3 font-medium underline">Back to sign in</Link></p>
    </section>
  );
}
