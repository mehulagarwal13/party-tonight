import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Mail, MailCheck } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { Me } from "../../../lib/types";

/** Confirm the email address, and choose whether booking and payout emails are sent. */
export function EmailSettings({ user }: { user: Me }) {
  const qc = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => api("/me/email/verify/request", { method: "POST" }),
    onSuccess: () => setMessage("We sent a link. Check your inbox (and spam)."),
    onError: (e) => setMessage(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });
  const toggle = useMutation({
    mutationFn: (enabled: boolean) => api("/me/email-preferences", { method: "PUT", body: JSON.stringify({ enabled }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["me"] }),
  });
  return (
    <section className="space-y-3 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60" aria-label="Email">
      <div className="flex items-start gap-3">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-border/60">
          {user.email_verified ? <MailCheck className="size-5 text-success" /> : <Mail className="size-5" />}
        </span>
        <div className="min-w-0 flex-1 leading-tight">
          <p className="truncate font-medium">{user.email}</p>
          <p className="text-sm text-muted">{user.email_verified ? "Confirmed" : "Not confirmed yet. Confirm it to get booking emails."}</p>
        </div>
        {!user.email_verified && <Button variant="outline" className="h-10 px-4 text-sm" loading={send.isPending} onClick={() => { setMessage(null); send.mutate(); }}>Send link</Button>}
      </div>
      {message && <p role="status" className="text-sm text-muted">{message}</p>}
      {user.email_verified && (
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 accent-primary" checked={user.email_notifications} disabled={toggle.isPending} onChange={(e) => toggle.mutate(e.target.checked)} />
          Email me about bookings, reminders and payouts
        </label>
      )}
    </section>
  );
}
