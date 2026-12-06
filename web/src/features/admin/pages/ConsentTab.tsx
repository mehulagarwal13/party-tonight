import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import type { AdminConsent } from "../../consent/types";
import { Empty, Loading, Row } from "../kit";

/** Look up signed agreements by person (id, username or email), party or booking. Every look is audited. */
export function ConsentTab() {
  const [form, setForm] = useState({ user: "", party: "", booking: "" });
  const [asked, setAsked] = useState<typeof form | null>(null);
  const params = new URLSearchParams(Object.entries(asked ?? {}).filter(([, v]) => v.trim()).map(([k, v]) => [k, v.trim()]));
  const q = useQuery({ queryKey: ["admin", "consents", params.toString()], queryFn: () => api<AdminConsent[]>(`/admin/consents?${params}`), enabled: !!asked && params.size > 0, retry: false });
  const field = (key: keyof typeof form, label: string) => (
    <label className="block space-y-1 text-sm font-medium">{label}
      <input value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} className="h-11 w-full rounded-xl border border-border bg-background px-3 text-base font-normal outline-none focus:border-primary" />
    </label>
  );
  return (
    <div className="space-y-4">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setAsked(form); }}>
        {field("user", "Person (username, email or id)")}
        {field("party", "Party id")}
        {field("booking", "Booking id")}
        <Button type="submit" className="h-10 px-4 text-sm" disabled={!Object.values(form).some((v) => v.trim())}>Find agreements</Button>
      </form>
      {q.isFetching && <Loading />}
      {q.isError && <p role="alert" className="text-sm text-danger">{q.error instanceof ApiError ? q.error.message : "Could not look up."}</p>}
      {q.data?.length === 0 && <Empty what="agreements for that search" />}
      <ul className="space-y-3">
        {q.data?.map((c) => (
          <Row key={c.id}>
            <p className="font-medium">{c.title}{c.party_title ? `: ${c.party_title}` : ""}</p>
            <p className="text-sm text-muted">@{c.username} signed as "{c.signed_name}" on {new Date(c.accepted_at).toLocaleString("en-IN")} · version {c.version}</p>
            <p className="break-all text-xs text-muted">IP {c.ip ?? "?"} · {c.user_agent ?? "no browser"} · SHA-256 {c.sha256}</p>
            <details className="text-sm"><summary className="min-h-11 cursor-pointer underline">Stored text and answers</summary>
              <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap rounded-xl bg-background p-3 font-sans text-[13px]">{c.text}{"\n\n"}{JSON.stringify(c.answers)}</pre>
            </details>
          </Row>
        ))}
      </ul>
    </div>
  );
}
