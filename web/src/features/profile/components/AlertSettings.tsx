import { useMutation, useQueryClient } from "@tanstack/react-query";
import { MessageCircle, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../../../lib/api";
import type { Me } from "../../../lib/types";

/** WhatsApp alerts (opt-in, needs a confirmed phone) and whether friends see the parties I go to. */
export function AlertSettings({ user }: { user: Me }) {
  const qc = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const change = useMutation({
    mutationFn: ({ path, enabled }: { path: string; field: "whatsapp_alerts" | "share_going"; enabled: boolean }) => api(path, { method: "PUT", body: JSON.stringify({ enabled }) }),
    // The box flips at once; a refusal puts it back when the profile is read again.
    onMutate: ({ field, enabled }) => { setMessage(null); qc.setQueryData<Me>(["me"], (old) => (old ? { ...old, [field]: enabled } : old)); },
    onError: (e) => setMessage(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["me"] }),
  });
  return (
    <section className="space-y-2 rounded-3xl bg-surface p-4 shadow-soft ring-1 ring-border/60" aria-label="Alerts and sharing">
      {user.whatsapp_available && (
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 size-5 accent-primary" checked={user.whatsapp_alerts} disabled={change.isPending || (!user.phone_verified && !user.whatsapp_alerts)} onChange={(e) => change.mutate({ path: "/me/whatsapp", field: "whatsapp_alerts", enabled: e.target.checked })} />
          <span className="leading-tight">
            <span className="flex items-center gap-1.5 font-medium"><MessageCircle aria-hidden className="size-4 text-[#25D366]" />WhatsApp alerts</span>
            <span className="text-muted">Your ticket, a reminder 2 hours before, and when a waitlist seat opens.{!user.phone_verified && <> <Link to="/verify" className="underline">Confirm your phone</Link> to switch this on.</>}</span>
          </span>
        </label>
      )}
      <label className="flex min-h-11 items-start gap-3 text-sm">
        <input type="checkbox" className="mt-0.5 size-5 accent-primary" checked={user.share_going} disabled={change.isPending} onChange={(e) => change.mutate({ path: "/me/share-going", field: "share_going", enabled: e.target.checked })} />
        <span className="leading-tight">
          <span className="flex items-center gap-1.5 font-medium"><Users aria-hidden className="size-4" />Friends see where I'm going</span>
          <span className="text-muted">People you follow who follow you back see which parties you have a ticket to.</span>
        </span>
      </label>
      {message && <p role="alert" className="text-sm text-danger">{message}</p>}
    </section>
  );
}
