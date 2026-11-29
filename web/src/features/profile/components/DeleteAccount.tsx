import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { Input } from "../../../components/ui/Input";
import { useT } from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { setTokens } from "../../../lib/auth";

/** Erase my account. Asks for the password and explains what goes and what has to be finished first. */
export function DeleteAccount() {
  const { logout } = useAuth();
  const t = useT();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const erase = useMutation({
    mutationFn: () => api("/me/delete", { method: "POST", body: JSON.stringify({ password }) }),
    onSuccess: () => { setTokens(null); void logout(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  if (!open) return <Button variant="ghost" full onClick={() => setOpen(true)}>{t("profile.deleteAccount")}</Button>;
  return (
    <form className="space-y-3 rounded-2xl border border-danger p-4" onSubmit={(e) => { e.preventDefault(); setError(null); erase.mutate(); }}>
      <p className="font-medium text-danger">Delete your account?</p>
      <p className="text-sm">Your name, email, phone, photo and payout details are erased and you are signed out everywhere. This cannot be undone. Bookings, parties and payouts that are still open must be finished first.</p>
      <Input label="Your password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={() => { setOpen(false); setPassword(""); setError(null); }}>Keep my account</Button>
        <Button type="submit" full loading={erase.isPending} disabled={password.length === 0}>Delete for good</Button>
      </div>
    </form>
  );
}
