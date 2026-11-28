import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { api, apiBlobUrl, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { AdminPartyRow, AdminPayout, AdminReport, AdminUser, AuditRow, PendingVerification } from "../../../lib/types";

const TABS = ["Listings", "People verification", "Reports", "Users", "Payouts", "Audit log"] as const;
type Tab = (typeof TABS)[number];

/** A button that asks for a reason (or note) first, then sends it. */
function WithReason({ label, onSend, min = 5, variant = "outline" }: { label: string; onSend: (text: string) => Promise<unknown>; min?: number; variant?: "outline" | "primary" }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => onSend(text.trim()),
    onSuccess: () => { setOpen(false); setText(""); setError(null); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Something went wrong."),
  });
  if (!open) return <Button className="h-10 px-4 text-sm" variant={variant} onClick={() => setOpen(true)}>{label}</Button>;
  return (
    <form className="flex w-full flex-col gap-2" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
      <input aria-label={`${label}: reason`} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Reason" className="h-11 rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" className="h-10 px-4 text-sm" disabled={text.trim().length < min} loading={send.isPending}>{label}</Button>
        <Button type="button" variant="ghost" className="h-10 px-4 text-sm" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}

const Row = ({ children }: { children: React.ReactNode }) => <li className="space-y-2 rounded-2xl border border-border bg-surface p-4">{children}</li>;
const Empty = ({ what }: { what: string }) => <p className="py-8 text-center text-muted">No {what}.</p>;

function useAdmin<T>(key: string, path: string) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", key, path], queryFn: () => api<T>(path) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  return { ...q, refresh };
}
const post = (path: string, body?: object) => api(path, { method: "POST", body: JSON.stringify(body ?? {}) });

function Listings() {
  const { data, refresh } = useAdmin<AdminPartyRow[]>("parties", "/admin/parties");
  if (data?.length === 0) return <Empty what="listings waiting for review" />;
  return (
    <ul className="space-y-3">
      {data?.map((p) => (
        <Row key={p.id}>
          <p className="font-medium">{p.title}</p>
          <p className="text-sm text-muted">by @{p.host_username} · {formatDateTime(p.start_at)}</p>
          <div className="flex flex-wrap gap-2">
            <Button className="h-10 px-4 text-sm" onClick={async () => { await post(`/admin/parties/${p.id}/approve`); void refresh(); }}>Approve</Button>
            <WithReason label="Reject" onSend={async (reason) => { await post(`/admin/parties/${p.id}/reject`, { reason }); void refresh(); }} />
          </div>
        </Row>
      ))}
    </ul>
  );
}

/** An evidence photo, loaded only when the reviewer asks (each look is written to the audit log). */
function Photo({ id, kind, label }: { id: string; kind: "id-photo" | "selfie"; label: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useMutation({
    mutationFn: () => apiBlobUrl(`/admin/verifications/${id}/${kind}`),
    onSuccess: (u) => { setUrl(u); setError(null); },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not load the photo."),
  });
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  if (url) return <img src={url} alt={label} className="max-h-80 w-full rounded-xl border border-border object-contain" />;
  return (
    <div>
      <Button variant="outline" className="h-10 px-4 text-sm" loading={load.isPending} onClick={() => load.mutate()}>Show {label}</Button>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}

function Verifications() {
  const { data, refresh } = useAdmin<PendingVerification[]>("verifications", "/admin/verifications");
  const [error, setError] = useState<string | null>(null);
  if (data?.length === 0) return <Empty what="people waiting to be verified" />;
  return (
    <ul className="space-y-3">
      {data?.map((v) => {
        const ready = v.id_photo && v.selfie;
        return (
          <Row key={v.id}>
            <p className="font-medium">{v.full_name} <span className="text-sm text-muted">@{v.username}</span></p>
            <p className="text-sm text-muted">Date of birth {v.declared_dob} · {v.id_type?.replace("_", " ") ?? "no ID type"} · phone {v.phone_verified ? "confirmed" : "not confirmed"} · account {v.account_age_days} day{v.account_age_days === 1 ? "" : "s"} old</p>
            {v.flags.map((f) => <p key={f} role="alert" className="rounded-lg bg-danger/10 px-3 py-1.5 text-sm font-medium text-danger">⚠ {f}</p>)}
            {ready ? (
              <>
                <p className="text-sm">The selfie must show this code on paper: <strong className="tracking-[0.2em]">{v.challenge}</strong>. Check that the name and date of birth on the ID match the account.</p>
                <div className="grid gap-2 sm:grid-cols-2"><Photo id={v.id} kind="id-photo" label="ID photo" /><Photo id={v.id} kind="selfie" label="selfie" /></div>
              </>
            ) : <p className="text-sm text-muted">Waiting for the person to add their photos.</p>}
            {error && <p role="alert" className="text-sm text-danger">{error}</p>}
            <div className="flex flex-wrap gap-2">
              <Button className="h-10 px-4 text-sm" disabled={!ready} onClick={async () => { setError(null); try { await post(`/admin/verifications/${v.id}/approve`); void refresh(); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not approve."); } }}>Approve</Button>
              <WithReason label="Reject" onSend={async (reason) => { await post(`/admin/verifications/${v.id}/reject`, { reason }); void refresh(); }} />
            </div>
          </Row>
        );
      })}
    </ul>
  );
}

function Reports() {
  const { data, refresh } = useAdmin<AdminReport[]>("reports", "/admin/reports?status=open");
  if (data?.length === 0) return <Empty what="open reports" />;
  return (
    <ul className="space-y-3">
      {data?.map((r) => (
        <Row key={r.id}>
          <p className="font-medium">{r.urgent && <span className="mr-2 text-danger">URGENT</span>}{r.category.replace("_", " ")}</p>
          <p className="text-sm text-muted">From @{r.reporter}{r.subject ? ` about @${r.subject}` : ""}{r.party_title ? ` · ${r.party_title}` : ""} · {formatDateTime(r.created_at)}</p>
          {r.details && <p className="text-sm">“{r.details}”</p>}
          <p className="text-xs text-muted">An open report holds the party's payout.</p>
          <div className="flex flex-wrap gap-2">
            <WithReason label="Resolve" min={3} onSend={async (notes) => { await post(`/admin/reports/${r.id}/resolve`, { outcome: "resolved", notes }); void refresh(); }} />
            <WithReason label="Dismiss" min={3} onSend={async (notes) => { await post(`/admin/reports/${r.id}/resolve`, { outcome: "dismissed", notes }); void refresh(); }} />
            {r.party_id && <WithReason label="Take party down and refund everyone" onSend={async (reason) => { await post(`/admin/parties/${r.party_id}/takedown`, { reason }); void refresh(); }} />}
            {r.party_id && <WithReason label="Refund every guest (party did not happen)" onSend={async (reason) => { await post(`/admin/parties/${r.party_id}/refund-all`, { reason }); void refresh(); }} />}
          </div>
        </Row>
      ))}
    </ul>
  );
}

function Users() {
  const [q, setQ] = useState("");
  const { data, refresh } = useAdmin<AdminUser[]>("users", `/admin/users?q=${encodeURIComponent(q.trim())}`);
  return (
    <div className="space-y-3">
      <input aria-label="Search people" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, username or email" className="h-12 w-full rounded-xl border border-border bg-surface px-4 text-base outline-none focus:border-primary" />
      {data?.length === 0 && <Empty what="people match" />}
      <ul className="space-y-3">
        {data?.map((u) => (
          <Row key={u.id}>
            <p className="font-medium">{u.full_name} <span className="text-sm text-muted">@{u.username}</span></p>
            <p className="text-sm text-muted">{u.email} · {u.role} · {u.verification_status}{u.is_host ? " · host" : ""}{u.strikes ? ` · ${u.strikes} strike${u.strikes === 1 ? "" : "s"}` : ""}</p>
            {u.status === "suspended" && <p className="text-sm text-danger">Suspended</p>}
            {u.role !== "admin" && (
              <WithReason
                label={u.status === "suspended" ? "Unsuspend" : "Suspend"}
                onSend={async (reason) => { await post(`/admin/users/${u.id}/${u.status === "suspended" ? "unsuspend" : "suspend"}`, { reason }); void refresh(); }}
              />
            )}
          </Row>
        ))}
      </ul>
    </div>
  );
}

function Payouts() {
  const { data, refresh } = useAdmin<AdminPayout[]>("payouts", "/admin/payouts");
  const run = useMutation({ mutationFn: () => post("/admin/payouts/run"), onSuccess: () => void refresh() });
  return (
    <div className="space-y-3">
      <Button variant="outline" loading={run.isPending} onClick={() => run.mutate()}>Run the payout check now</Button>
      {data?.length === 0 && <Empty what="payouts yet" />}
      <ul className="space-y-3">
        {data?.map((p) => (
          <Row key={p.id}>
            <p className="font-medium">{p.party_title} <span className="text-sm text-muted">@{p.host}</span></p>
            <p className="text-sm">{formatPrice(p.amount_paise)} · <span className={p.status === "released" ? "" : "font-medium text-warning"}>{p.status}</span> · {p.attended} guest{p.attended === 1 ? "" : "s"} checked in</p>
            <p className="text-xs text-muted">{p.status === "released" ? `Released ${formatDateTime(p.released_at)}` : `Due ${formatDateTime(p.release_after)}`}{p.status === "paused" ? " · held by an open report" : ""}{p.status === "held" ? " · nobody was checked in, so the money waits for you" : ""}</p>
            {p.status === "held" && (
              <div className="flex flex-wrap gap-2">
                <WithReason label="It happened: release" onSend={async (reason) => { await post(`/admin/payouts/${p.id}/release`, { reason }); void refresh(); }} />
                <WithReason label="It did not happen: refund guests" onSend={async (reason) => { await post(`/admin/parties/${p.party_id}/refund-all`, { reason }); void refresh(); }} />
              </div>
            )}
          </Row>
        ))}
      </ul>
    </div>
  );
}

function Audit() {
  const { data } = useAdmin<AuditRow[]>("audit", "/admin/audit");
  if (data?.length === 0) return <Empty what="admin actions yet" />;
  return (
    <ul className="space-y-2">
      {data?.map((a) => (
        <li key={a.id} className="rounded-xl border border-border bg-surface p-3 text-sm">
          <span className="font-medium">{a.action}</span> by @{a.actor} <span className="text-muted">· {formatDateTime(a.created_at)}</span>
          {a.data && <p className="break-words text-xs text-muted">{JSON.stringify(a.data)}</p>}
        </li>
      ))}
    </ul>
  );
}

const PANELS: Record<Tab, () => React.JSX.Element> = { Listings, "People verification": Verifications, Reports, Users, Payouts, "Audit log": Audit };

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("Listings");
  const Panel = PANELS[tab];
  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl">Admin</h1>
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" role="tablist">
        {TABS.map((t) => <FilterChip key={t} label={t} active={tab === t} onClick={() => setTab(t)} />)}
      </div>
      <Panel />
    </section>
  );
}
