import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { Select } from "../../../components/ui/Select";
import { Textarea } from "../../../components/ui/Textarea";
import { api, ApiError } from "../../../lib/api";
import type { ReportOut } from "../../../lib/types";

const CATEGORIES = [
  ["safety", "Safety concern"],
  ["harassment", "Harassment"],
  ["fake_listing", "Fake or misleading listing"],
  ["no_show", "No-show"],
  ["other", "Something else"],
] as const;

type Props = { partyId?: string; subject?: string; label?: string };

/** Report a party or a person. Reports made during a party are flagged urgent for the team. */
export function ReportSheet({ partyId, subject, label = "Report a problem" }: Props) {
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState("safety");
  const [details, setDetails] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<ReportOut | null>(null);

  const send = useMutation({
    mutationFn: () => api<ReportOut>("/reports", { method: "POST", body: JSON.stringify({ party_id: partyId, subject, category, details }) }),
    onSuccess: setSent,
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong. Try again."),
  });

  if (sent) return <p role="status" className="rounded-xl border border-border p-3 text-sm">Thank you. Our team will look at this{sent.urgent ? " right away" : ""}.</p>;
  if (!open) return <Button variant="ghost" onClick={() => setOpen(true)}>{label}</Button>;

  return (
    <form className="space-y-3 rounded-2xl border border-border p-4" onSubmit={(e) => { e.preventDefault(); setError(null); send.mutate(); }}>
      <Select label="What happened?" options={CATEGORIES} value={category} onChange={(e) => setCategory(e.target.value)} />
      <Textarea label="Details (optional)" rows={3} maxLength={1000} value={details} onChange={(e) => setDetails(e.target.value)} />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-3">
        <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
        <Button type="submit" full loading={send.isPending}>Send report</Button>
      </div>
    </form>
  );
}
