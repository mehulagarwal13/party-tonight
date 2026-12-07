import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { api, apiBlobUrl, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { components } from "../../../types/api";
import { Empty, Failed, Loading, Row, WithReason, post, useAdmin } from "../kit";

type S = components["schemas"];
const money = (p: number) => (p === 0 ? "₹0" : formatPrice(p));
const field = "h-11 w-full rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary";
const err = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");
const pill = (text: string, tone: "ok" | "warn" | "bad" | "plain" = "plain") => (
  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${{ ok: "bg-success/15 text-success", warn: "bg-warning/15 text-warning", bad: "bg-danger/10 text-danger", plain: "bg-border" }[tone]}`}>{text}</span>
);

/** A small form that sends one admin action, with its own error line. */
function Form({ label, fields, onSend, children }: { label: string; fields: { name: string; placeholder: string; type?: string; min?: number }[]; onSend: (v: Record<string, string>) => Promise<unknown>; children?: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const [v, setV] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const run = useMutation({ mutationFn: () => onSend(v), onSuccess: () => { setOpen(false); setV({}); setError(null); }, onError: (e) => setError(err(e)) });
  if (!open) return <Button className="h-10 px-4 text-sm" variant="outline" onClick={() => setOpen(true)}>{label}</Button>;
  return (
    <form className="flex w-full flex-col gap-2" onSubmit={(e) => { e.preventDefault(); if (!run.isPending) run.mutate(); }}>
      {fields.map((f) => <input key={f.name} aria-label={`${label}: ${f.placeholder}`} type={f.type ?? "text"} min={f.min} step="any" value={v[f.name] ?? ""} onChange={(e) => setV({ ...v, [f.name]: e.target.value })} placeholder={f.placeholder} className={field} />)}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" className="h-10 px-4 text-sm" loading={run.isPending} disabled={fields.some((f) => !(v[f.name] ?? "").trim())}>{label}</Button>
        {children}
        <Button type="button" variant="ghost" className="h-10 px-4 text-sm" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}

/** A CSV that needs the admin's sign-in, so it is fetched as a file and saved. */
function DownloadCsv({ path, file, label }: { path: string; file: string; label: string }) {
  const [error, setError] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: async () => {
      const url = await apiBlobUrl(path);
      const a = document.createElement("a");
      a.href = url;
      a.download = file;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    onSuccess: () => setError(null),
    onError: (e) => setError(err(e)),
  });
  return <div><Button variant="outline" loading={run.isPending} onClick={() => run.mutate()}>{label}</Button>{error && <p role="alert" className="text-sm text-danger">{error}</p>}</div>;
}

const BOOKING_STATUSES = ["", "pending_payment", "confirmed", "checked_in", "completed", "requested", "cancelled_by_guest", "cancelled_by_host", "refunded", "rejected", "expired"];

/** Find any booking (by id, guest or party) and refund it when the money must go back. */
export function Bookings() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const { data, refresh, isPending, isError, refetch } = useAdmin<S["AdminBooking"][]>("bookings", `/admin/bookings?q=${encodeURIComponent(q.trim())}${status ? `&status=${status}` : ""}`);
  return (
    <div className="space-y-3">
      <input aria-label="Search bookings" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Booking id, guest email or @username, or party title" className={field} />
      <div className="flex gap-2 overflow-x-auto pb-1">{BOOKING_STATUSES.map((s) => <FilterChip key={s} label={s ? s.replace("_", " ") : "Any status"} active={status === s} onClick={() => setStatus(s)} />)}</div>
      {isPending && <Loading />}
      {isError && <Failed retry={() => void refetch()} />}
      {data?.length === 0 && <Empty what="bookings match" />}
      <ul className="space-y-3">
        {data?.map((b) => {
          const refundable = b.paid_paise > b.refunded_paise && ["confirmed", "checked_in", "completed"].includes(b.status);
          return (
            <Row key={b.id}>
              <p className="font-medium">{b.party_title} <span className="ml-1">{pill(b.status.replace("_", " "))}</span></p>
              <p className="text-sm text-muted">@{b.guest} · {b.guest_email} · {b.quantity} seat{b.quantity === 1 ? "" : "s"} · {formatDateTime(b.created_at)}</p>
              <p className="text-sm">Paid {money(b.paid_paise)}{b.refunded_paise > 0 && <> · <span className="text-warning">refunded {money(b.refunded_paise)}</span></>}{b.payment_status && <span className="text-muted"> · payment {b.payment_status.replace("_", " ")}</span>}</p>
              <p className="break-all text-xs text-muted">{b.id}</p>
              {refundable && <WithReason label="Refund this booking" onSend={async (reason) => { await post(`/admin/bookings/${b.id}/refund`, { reason }); void refresh(); }} />}
            </Row>
          );
        })}
      </ul>
    </div>
  );
}

const Stat = ({ label, value }: { label: string; value: string }) => <div className="rounded-xl bg-background p-3"><dt className="text-xs text-muted">{label}</dt><dd className="text-lg font-medium">{value}</dd></div>;

/** A person's points: adjust (up or down) and revoke a single award, each with a reason. */
function PointsAdmin({ id }: { id: string }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["admin", "points", id], queryFn: () => api<S["AdminPointsOut"]>(`/admin/users/${id}/points`), enabled: open });
  const done = () => qc.invalidateQueries({ queryKey: ["admin"] });
  if (!open) return <Button className="h-10 px-4 text-sm" variant="outline" onClick={() => setOpen(true)}>Points</Button>;
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <Failed retry={() => void q.refetch()} />;
  return (
    <div className="w-full space-y-2 rounded-xl border border-border p-3 text-sm">
      <p className="font-medium">{q.data.balance} points to spend · {q.data.lifetime} lifetime</p>
      <Form label="Adjust points" fields={[{ name: "points", placeholder: "Points to add (negative to take away, up to 1000)", type: "number" }, { name: "reason", placeholder: "Reason" }]} onSend={async (v) => { await post(`/admin/users/${id}/points`, { points: Math.round(Number(v.points)), reason: v.reason.trim() }); await done(); }} />
      <ul className="space-y-1">
        {q.data.entries.slice(0, 8).map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-2 border-t border-border pt-1">
            <span className="min-w-0 truncate">{e.points > 0 ? "+" : ""}{e.points} · {e.label} <span className="text-muted">· {formatDateTime(e.earned_at)}</span></span>
            {e.points > 0 && <WithReason label="Revoke" min={3} onSend={async (reason) => { await post(`/admin/points/${e.id}/revoke`, { reason }); await done(); }} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Everything about one person, and the actions that go with it. */
export function UserDetail({ id }: { id: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "user", id], queryFn: () => api<S["AdminUserDetail"]>(`/admin/users/${id}`) });
  const done = () => qc.invalidateQueries({ queryKey: ["admin"] });
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <Failed retry={() => void q.refetch()} />;
  const u = q.data;
  const dealOn = u.commission_bps_override != null && u.override_until != null && new Date(u.override_until) > new Date();
  return (
    <div className="w-full space-y-3 rounded-xl border border-border bg-background p-3 text-sm">
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat label="Bookings" value={String(u.bookings)} />
        <Stat label="Spent" value={money(u.spent_paise)} />
        <Stat label="Wallet credit" value={money(u.credit_paise)} />
        <Stat label="Rating" value={u.rating_count ? `${u.rating_avg.toFixed(1)} (${u.rating_count})` : "none yet"} />
        <Stat label="Parties hosted" value={String(u.parties_hosted)} />
        <Stat label="Reports against" value={String(u.open_reports_against)} />
        <Stat label="Reports filed" value={String(u.reports_filed)} />
        <Stat label="Open support" value={String(u.open_support_tickets)} />
      </dl>
      <p className="flex flex-wrap gap-2">{pill(u.email_verified ? "email confirmed" : "email not confirmed", u.email_verified ? "ok" : "warn")}{pill(u.phone_verified ? "phone confirmed" : "no phone", u.phone_verified ? "ok" : "plain")}{u.city && pill(u.city)}{u.is_host && pill(u.payout_handle ? `UPI ${u.payout_handle}` : "no UPI yet", u.payout_handle ? "ok" : "warn")}{dealOn && pill(`deal: ${(u.commission_bps_override! / 100).toFixed(2)}% until ${formatDateTime(u.override_until)}`, "warn")}</p>
      {u.recent_bookings.length > 0 && <ul className="space-y-1">{u.recent_bookings.map((b) => <li key={b.id} className="flex justify-between gap-2"><span className="truncate">{b.party_title} <span className="text-muted">· {b.status.replace("_", " ")}</span></span><span className="shrink-0">{money(b.amount_paise)}</span></li>)}</ul>}
      {u.role !== "admin" && (
        <div className="flex flex-wrap gap-2">
          <Form label="Give credit" fields={[{ name: "rupees", placeholder: "Amount in rupees (1 to 5000)", type: "number", min: 1 }, { name: "reason", placeholder: "Reason" }]} onSend={async (v) => { await post(`/admin/users/${id}/credit`, { amount_paise: Math.round(Number(v.rupees) * 100), reason: v.reason.trim() }); await done(); }} />
          <WithReason label="Add a strike" onSend={async (reason) => { await post(`/admin/users/${id}/strike`, { change: 1, reason }); await done(); }} />
          {u.strikes > 0 && <WithReason label="Remove a strike" onSend={async (reason) => { await post(`/admin/users/${id}/strike`, { change: -1, reason }); await done(); }} />}
          <PointsAdmin id={id} />
          {u.is_host && (
            <>
              <Form label="Launch deal on commission" fields={[{ name: "percent", placeholder: "Commission in percent (0 to 25)", type: "number", min: 0 }, { name: "days", placeholder: "For how many days (1 to 365)", type: "number", min: 1 }, { name: "reason", placeholder: "Reason" }]} onSend={async (v) => { await api(`/admin/hosts/${id}/commission`, { method: "PUT", body: JSON.stringify({ bps: Math.round(Number(v.percent) * 100), days: Number(v.days), reason: v.reason.trim() }) }); await done(); }} />
              {dealOn && <WithReason label="End the deal" onSend={async (reason) => { await api(`/admin/hosts/${id}/commission`, { method: "PUT", body: JSON.stringify({ reason }) }); await done(); }} />}
            </>
          )}
        </div>
      )}
    </div>
  );
}

/** Every payment in a period with what went back: the accountant's view. */
export function Ledger() {
  const [days, setDays] = useState(30);
  const { data, isPending, isError, refetch } = useAdmin<S["LedgerRow"][]>("ledger", `/admin/ledger?days=${days}`);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {[7, 30, 90, 365].map((d) => <FilterChip key={d} label={d === 365 ? "1 year" : `${d} days`} active={days === d} onClick={() => setDays(d)} />)}
        <DownloadCsv path={`/admin/ledger/export?days=${days}`} file="payments.csv" label="Download CSV" />
      </div>
      {isPending && <Loading />}
      {isError && <Failed retry={() => void refetch()} />}
      {data?.length === 0 && <Empty what="payments in this period" />}
      {data && data.length === 100 && <p className="text-xs text-muted">Showing the latest 100. The CSV has all of them.</p>}
      <ul className="space-y-2">
        {data?.map((r) => (
          <li key={r.payment_id} className="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface p-3 text-sm">
            <span className="min-w-0"><span className="block truncate font-medium">{r.party_title}</span><span className="text-xs text-muted">@{r.guest} · {formatDateTime(r.created_at)} · {r.status.replace("_", " ")}</span></span>
            <span className="shrink-0 text-right">{money(r.amount_paise)}{r.refunded_paise > 0 && <span className="block text-xs text-warning">−{money(r.refunded_paise)} refunded</span>}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Take down abusive or fake reviews. The person's rating is worked out again from what is left. */
export function Reviews() {
  const [q, setQ] = useState("");
  const { data, refresh, isPending, isError, refetch } = useAdmin<S["AdminReview"][]>("reviews", `/admin/reviews?q=${encodeURIComponent(q.trim())}`);
  return (
    <div className="space-y-3">
      <input aria-label="Search reviews" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Words in the review, a username or a party" className={field} />
      {isPending && <Loading />}
      {isError && <Failed retry={() => void refetch()} />}
      {data?.length === 0 && <Empty what="reviews match" />}
      <ul className="space-y-3">
        {data?.map((r) => (
          <Row key={r.id}>
            <p className="font-medium">{"★".repeat(r.stars)}<span className="text-border-strong">{"★".repeat(5 - r.stars)}</span> <span className="text-sm font-normal text-muted">@{r.author} about @{r.subject} · {r.party_title}</span></p>
            {r.text && <p className="text-sm">“{r.text}”</p>}
            <WithReason label="Remove review" onSend={async (reason) => { await post(`/admin/reviews/${r.id}/delete`, { reason }); void refresh(); }} />
          </Row>
        ))}
      </ul>
    </div>
  );
}

/** Is the machinery running? Anything red here means a customer is being let down right now. */
export function Health() {
  const { data: h, isPending, isError, refetch } = useAdmin<S["Health"]>("health", "/admin/health");
  if (isPending) return <Loading />;
  if (isError || !h) return <Failed retry={() => void refetch()} />;
  const live = h.environment === "production";
  const checks: [string, string, "ok" | "warn" | "bad"][] = [
    ["Background jobs", h.jobs_enabled ? "running in this server" : "switched off here (a worker must run them)", h.jobs_enabled ? "ok" : "warn"],
    ["Unpaid holds that should have expired", String(h.stale_holds), h.stale_holds ? "bad" : "ok"],
    ["Email", h.email_configured ? "mail server set" : "no mail server: emails are only logged", h.email_configured || !live ? "ok" : "bad"],
    ["Emails waiting to send", String(h.emails_pending), h.emails_pending > 20 ? "warn" : "ok"],
    ["Emails that gave up", h.emails_failed ? `${h.emails_failed}${h.last_email_error ? `: ${h.last_email_error}` : ""}` : "0", h.emails_failed ? "bad" : "ok"],
    ["Payments", h.payment_provider === "mock" ? "the pretend gateway (no real money)" : h.payment_provider, h.payment_provider === "mock" && live ? "bad" : "ok"],
    ["Payment events, last 24 hours", `${h.webhooks_24h}${h.last_webhook_at ? ` · last ${formatDateTime(h.last_webhook_at)}` : " · none yet"}`, "ok"],
    ["Chargebacks open", String(h.open_chargebacks), h.open_chargebacks ? "warn" : "ok"],
  ];
  const jobTone = (state: string): "ok" | "warn" | "bad" => (state === "ok" ? "ok" : state === "never" ? "warn" : "bad");
  const jobText = (j: S["JobHealth"]) =>
    j.state === "ok" ? `worked ${formatDateTime(j.last_ok_at)}`
    : j.state === "never" ? "has not reported (is the worker running?)"
    : j.state === "late" ? `stopped: last worked ${formatDateTime(j.last_ok_at)}`
    : `failing: ${j.last_error ?? "unknown error"}`;
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Environment: {h.environment}</p>
      <ul className="space-y-2">{checks.map(([name, value, tone]) => <li key={name} className="flex items-start justify-between gap-3 rounded-xl border border-border bg-surface p-3 text-sm"><span>{name}</span><span className="flex items-center gap-2 text-right">{value}{pill(tone === "ok" ? "OK" : tone === "warn" ? "Look" : "Fix", tone)}</span></li>)}</ul>
      <h3 className="pt-2 font-serif text-xl">Background jobs</h3>
      <ul className="space-y-2">{h.jobs.map((j) => <li key={j.name} className="flex items-start justify-between gap-3 rounded-xl border border-border bg-surface p-3 text-sm"><span><span className="font-mono">{j.name}</span><span className="block text-xs text-muted">every {j.every_seconds >= 60 ? `${Math.round(j.every_seconds / 60)} min` : `${j.every_seconds}s`} · {j.runs} runs</span></span><span className="flex items-center gap-2 text-right">{jobText(j)}{pill(jobTone(j.state) === "ok" ? "OK" : jobTone(j.state) === "warn" ? "Look" : "Fix", jobTone(j.state))}</span></li>)}</ul>
    </div>
  );
}

/** The rates the business runs on. A change prices new bookings only; old ones keep their rate. */
export function Settings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "settings"], queryFn: () => api<S["SettingsOut"]>("/admin/settings") });
  const [v, setV] = useState<{ fee?: string; commission?: string; superhost?: string }>({});
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => api("/admin/settings", { method: "PATCH", body: JSON.stringify({ guest_fee_bps: Math.round(Number(fee) * 100), host_commission_bps: Math.round(Number(commission) * 100), superhost_commission_bps: Math.round(Number(superhost) * 100) }) }),
    onSuccess: () => { setSaved(true); setV({}); void qc.invalidateQueries({ queryKey: ["admin"] }); },
  });
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <Failed retry={() => void q.refetch()} />;
  const fee = v.fee ?? String(q.data.guest_fee_bps / 100);
  const commission = v.commission ?? String(q.data.host_commission_bps / 100);
  const superhost = v.superhost ?? String(q.data.superhost_commission_bps / 100);
  const bad = [fee, commission, superhost].some((x) => x.trim() === "" || !(Number(x) >= 0 && Number(x) <= 25));
  const edit = (patch: typeof v) => { setSaved(false); setV({ ...v, ...patch }); };
  return (
    <form className="max-w-md space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <label className="block space-y-1 text-sm font-medium">Service fee the guest pays on top (%)<input type="number" step="0.01" min={0} max={25} value={fee} onChange={(e) => edit({ fee: e.target.value })} className={field} /></label>
      <label className="block space-y-1 text-sm font-medium">Commission we keep from the host (%)<input type="number" step="0.01" min={0} max={25} value={commission} onChange={(e) => edit({ commission: e.target.value })} className={field} /></label>
      <label className="block space-y-1 text-sm font-medium">Commission for Superhosts (%)<input type="number" step="0.01" min={0} max={25} value={superhost} onChange={(e) => edit({ superhost: e.target.value })} className={field} /></label>
      <p className="text-sm text-muted">Changes apply to new bookings only. A booking keeps the rates it was priced with. No rate can go above 25%. A Superhost pays the lower of their rate and the normal one.</p>
      {save.isError && <p role="alert" className="text-sm text-danger">{err(save.error)}</p>}
      {saved && <p role="status" className="text-sm text-success">Saved.</p>}
      <Button type="submit" loading={save.isPending} disabled={bad || Object.keys(v).length === 0}>Save rates</Button>
    </form>
  );
}
