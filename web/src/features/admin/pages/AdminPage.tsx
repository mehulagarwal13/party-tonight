import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Overview } from "./Overview";
import { Disputes, Flags, Funnel, PartySearch, SupportInbox } from "./OpsTabs";
import { CodesPanel } from "../../host/components/CodesPanel";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, apiBlobUrl, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { AdminPartyRow, AdminPayout, PartyOut, AdminReport, AdminUser, AuditRow, PendingVerification } from "../../../lib/types";

const TABS = ["Overview", "Listings", "Find a listing", "People verification", "Reports", "Users", "Payouts", "Chargebacks", "Support", "Funnel", "Promo codes", "Switches", "Audit log"] as const;
type Tab = (typeof TABS)[number];

/** A button that asks for a reason (or note) first, then sends it. */
function WithReason({ label, onSend, min = 5, variant = "outline", placeholder = "Reason" }: { label: string; onSend: (text: string) => Promise<unknown>; min?: number; variant?: "outline" | "primary"; placeholder?: string }) {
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
      <input aria-label={`${label}: reason`} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} className="h-11 rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary" />
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <div className="flex gap-2">
        <Button type="submit" className="h-10 px-4 text-sm" disabled={text.trim().length < min} loading={send.isPending}>{label}</Button>
        <Button type="button" variant="ghost" className="h-10 px-4 text-sm" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>
  );
}

/** A button that runs an admin action, shows that it is working, and shows why it failed. */
function Act({ label, run, disabled }: { label: string; run: () => Promise<unknown>; disabled?: boolean }) {
  const qc = useQueryClient();
  const m = useMutation({ mutationFn: run, onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }) });
  return (
    <div>
      <Button className="h-10 px-4 text-sm" disabled={disabled} loading={m.isPending} onClick={() => m.mutate()}>{label}</Button>
      {m.isError && <p role="alert" className="text-sm text-danger">{m.error instanceof ApiError ? m.error.message : "Something went wrong."}</p>}
    </div>
  );
}

const Loading = () => <div className="space-y-3" aria-busy="true"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>;
const Failed = ({ retry }: { retry: () => void }) => <p role="alert" className="py-8 text-center text-danger">Could not load this list. <button className="underline" onClick={retry}>Try again</button></p>;

const Row = ({ children }: { children: React.ReactNode }) => <li className="space-y-2 rounded-2xl border border-border bg-surface p-4">{children}</li>;
const Empty = ({ what }: { what: string }) => <p className="py-8 text-center text-muted">No {what}.</p>;

function useAdmin<T>(key: string, path: string) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", key, path], queryFn: () => api<T>(path) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  return { ...q, refresh };
}
const post = (path: string, body?: object) => api(path, { method: "POST", body: JSON.stringify(body ?? {}) });

/** The whole listing, loaded when the reviewer opens it: photos, text, address, prices. */
function Look({ id }: { id: string }) {
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["admin", "party", id], queryFn: () => api<PartyOut>(`/admin/parties/${id}`), enabled: open });
  if (!open) return <Button variant="outline" className="h-10 px-4 text-sm" onClick={() => setOpen(true)}>Look at the listing</Button>;
  if (q.isPending) return <Loading />;
  if (q.isError || !q.data) return <Failed retry={() => void q.refetch()} />;
  const p = q.data;
  return (
    <div className="space-y-2 rounded-xl border border-border bg-background p-3 text-sm">
      <div className="flex gap-2 overflow-x-auto">{p.photos.map((ph) => <img key={ph.id} src={ph.url} alt="" className="h-28 rounded-lg object-cover" />)}</div>
      <p>{p.description}</p>
      <p><strong>Address:</strong> {p.full_address} ({p.area_label})</p>
      <p><strong>Capacity:</strong> {p.capacity} · <strong>Min age:</strong> {p.min_age} · <strong>Alcohol:</strong> {p.alcohol_policy} · <strong>Join:</strong> {p.booking_mode}</p>
      <p><strong>Tickets:</strong> {p.tiers.map((t) => `${t.name} ${formatPrice(t.price_paise)} × ${t.quantity}`).join(", ")}</p>
      {p.rules.length > 0 && <p><strong>Rules:</strong> {p.rules.join("; ")}</p>}
      <p className="text-muted">Check: do the photos match the address? Is the address real? Is the price sensible for this kind of party?</p>
    </div>
  );
}

function Listings() {
  const { data, refresh, isPending, isError, refetch } = useAdmin<AdminPartyRow[]>("parties", "/admin/parties");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [outcome, setOutcome] = useState<string | null>(null);
  const toggle = (id: string) => setPicked((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const doBulk = async (action: "approve" | "reject", reason = "") => {
    const r = await api<{ done: string[]; failed: Record<string, string> }>("/admin/parties/bulk", { method: "POST", body: JSON.stringify({ ids: [...picked], action, reason }) });
    const bad = Object.keys(r.failed).length;
    setOutcome(`${r.done.length} done${bad ? `, ${bad} could not be done: ${Object.values(r.failed).join("; ")}` : ""}.`);
    setPicked(new Set());
    void refresh();
  };
  if (isPending) return <Loading />;
  if (isError) return <Failed retry={() => void refetch()} />;
  if (data?.length === 0) return <Empty what="listings waiting for review" />;
  return (
    <div className="space-y-3">
      {picked.size > 0 && (
        <div className="sticky top-16 z-10 space-y-2 rounded-2xl border border-border-strong/40 bg-surface p-3 shadow-lift">
          <p className="text-sm font-medium">{picked.size} selected</p>
          <div className="flex flex-wrap gap-2">
            <Act label="Approve selected" run={() => doBulk("approve")} />
            <WithReason label="Reject selected" onSend={(reason) => doBulk("reject", reason)} />
            <Button variant="ghost" className="h-10 px-4 text-sm" onClick={() => setPicked(new Set())}>Clear</Button>
          </div>
        </div>
      )}
      {outcome && <p role="status" className="rounded-xl border border-border p-3 text-sm">{outcome}</p>}
    <ul className="space-y-3">
      {data?.map((p) => (
        <Row key={p.id}>
          <label className="flex min-h-11 items-center gap-3"><input type="checkbox" className="size-5 accent-primary" checked={picked.has(p.id)} onChange={() => toggle(p.id)} aria-label={`Select ${p.title}`} /><span className="font-medium">{p.title}</span></label>
          <p className="text-sm text-muted">by @{p.host_username} · {formatDateTime(p.start_at)}</p>
          <p className="flex flex-wrap gap-2 text-xs">
            {p.host_new ? <span className="rounded-full bg-warning/15 px-2 py-0.5 font-medium text-warning">New host: look closely</span> : <span className="rounded-full bg-success/15 px-2 py-0.5 text-success">Trusted host</span>}
            {p.host_strikes > 0 && <span className="rounded-full bg-danger/10 px-2 py-0.5 font-medium text-danger">{p.host_strikes} strike{p.host_strikes === 1 ? "" : "s"}</span>}
            {p.was_live_before && <span className="rounded-full bg-danger/10 px-2 py-0.5 font-medium text-danger">Pulled from sale after an edit or reports</span>}
          </p>
          <Look id={p.id} />
          <div className="flex flex-wrap gap-2">
            <Act label="Approve" run={() => post(`/admin/parties/${p.id}/approve`)} />
            <WithReason label="Reject" onSend={async (reason) => { await post(`/admin/parties/${p.id}/reject`, { reason }); void refresh(); }} />
            {p.was_live_before && <WithReason label="Take down and refund everyone" onSend={async (reason) => { await post(`/admin/parties/${p.id}/takedown`, { reason }); void refresh(); }} />}
          </div>
        </Row>
      ))}
    </ul>
    </div>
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
  const { data, refresh, isPending, isError, refetch } = useAdmin<PendingVerification[]>("verifications", "/admin/verifications");
  if (isPending) return <Loading />;
  if (isError) return <Failed retry={() => void refetch()} />;
  if (data?.length === 0) return <Empty what="people waiting to be verified" />;
  return (
    <ul className="space-y-3">
      {data?.map((v) => {
        const byFace = v.method === "face";
        const ready = byFace ? v.selfie : v.id_photo && v.selfie;
        return (
          <Row key={v.id}>
            <p className="font-medium">{v.full_name} <span className="text-sm text-muted">@{v.username}</span></p>
            <p className="text-sm text-muted">Declared date of birth {v.declared_dob} · {byFace ? `face match ${v.face_score != null ? v.face_score.toFixed(2) : "not measured"} (clear match from 0.45)` : v.id_type?.replace("_", " ") ?? "no ID type"} · phone {v.phone_verified ? "confirmed" : "not confirmed"} · account {v.account_age_days} day{v.account_age_days === 1 ? "" : "s"} old</p>
            {v.flags.map((f) => <p key={f} role="alert" className="rounded-lg bg-danger/10 px-3 py-1.5 text-sm font-medium text-danger">⚠ {f}</p>)}
            {byFace && ready ? (
              <>
                <p className="text-sm">Is the person in the live selfie the same as in the profile picture? Both should be one clear face. Approve only if you are sure.</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {v.profile_photo_url ? <img src={`${import.meta.env.VITE_API_URL ?? ""}${v.profile_photo_url}`} alt="Profile picture" className="max-h-80 w-full rounded-xl border border-border object-contain" /> : <p className="text-sm text-muted">No profile picture.</p>}
                  <Photo id={v.id} kind="selfie" label="live selfie" />
                </div>
              </>
            ) : ready ? (
              <>
                <p className="text-sm">The selfie must show this code on paper: <strong className="tracking-[0.2em]">{v.challenge}</strong>. Check that the name and date of birth on the ID match the account, and that the ID number ends in <strong className="tracking-[0.2em]">{v.id_last4 ?? "—"}</strong>.</p>
                <div className="grid gap-2 sm:grid-cols-2"><Photo id={v.id} kind="id-photo" label="ID photo" /><Photo id={v.id} kind="selfie" label="selfie" /></div>
              </>
            ) : <p className="text-sm text-muted">Waiting for the person to add their photos.</p>}
            <div className="flex flex-wrap gap-2">
              <Act label="Approve" disabled={!ready} run={() => post(`/admin/verifications/${v.id}/approve`)} />
              <WithReason label="Reject" onSend={async (reason) => { await post(`/admin/verifications/${v.id}/reject`, { reason }); void refresh(); }} />
            </div>
          </Row>
        );
      })}
    </ul>
  );
}

function Reports() {
  const { data, refresh, isPending, isError, refetch } = useAdmin<AdminReport[]>("reports", "/admin/reports?status=open");
  if (isPending) return <Loading />;
  if (isError) return <Failed retry={() => void refetch()} />;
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
  const { data, refresh, isPending, isError, refetch } = useAdmin<AdminUser[]>("users", `/admin/users?q=${encodeURIComponent(q.trim())}`);
  return (
    <div className="space-y-3">
      <input aria-label="Search people" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, username or email" className="h-12 w-full rounded-xl border border-border bg-surface px-4 text-base outline-none focus:border-primary" />
      {isPending && <Loading />}
      {isError && <Failed retry={() => void refetch()} />}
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

/** The released, unpaid payouts as a CSV (it holds UPI ids, so the file is fetched with the admin's sign-in). */
function ExportCsv() {
  const [error, setError] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: async () => {
      const url = await apiBlobUrl("/admin/payouts/export");
      const a = document.createElement("a");
      a.href = url;
      a.download = "payouts-to-send.csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
    onSuccess: () => setError(null),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not download."),
  });
  return (
    <div>
      <Button variant="outline" loading={run.isPending} onClick={() => run.mutate()}>Download CSV to send</Button>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}

function Payouts() {
  const { data, refresh, isPending, isError, refetch } = useAdmin<AdminPayout[]>("payouts", "/admin/payouts");
  const run = useMutation({ mutationFn: () => post("/admin/payouts/run"), onSuccess: () => void refresh() });
  if (isPending) return <Loading />;
  if (isError) return <Failed retry={() => void refetch()} />;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" loading={run.isPending} onClick={() => run.mutate()}>Run the payout check now</Button>
        <ExportCsv />
      </div>
      <p className="text-sm text-muted">Approved payouts wait here until you send the money from your bank or UPI app. Download the list, transfer, then record each bank reference with "Mark paid".</p>
      {data?.length === 0 && <Empty what="payouts yet" />}
      <ul className="space-y-3">
        {data?.map((p) => (
          <Row key={p.id}>
            <p className="font-medium">{p.party_title} <span className="text-sm text-muted">@{p.host}</span></p>
            <p className="text-sm">{formatPrice(p.amount_paise)} · <span className={p.status === "released" ? "" : "font-medium text-warning"}>{p.status}</span> · {p.attended} guest{p.attended === 1 ? "" : "s"} checked in</p>
            <p className="text-xs text-muted">{p.status === "released" ? `Released ${formatDateTime(p.released_at)}` : `Due ${formatDateTime(p.release_after)}`}{p.status === "paused" ? " · held by an open report" : ""}{p.status === "held" ? " · nobody was checked in, so the money waits for you" : ""}</p>
            {(p.status === "released" || p.status === "paid") && <p className="text-xs text-muted">UPI {p.upi ?? "not set"}{p.status === "paid" ? ` · paid ${formatDateTime(p.paid_at)} · ref ${p.payment_reference}` : ""}</p>}
            {p.status === "released" && p.amount_paise > 0 && (
              <WithReason label="Mark paid" min={6} placeholder="Bank reference (UTR)" onSend={async (reference) => { await post("/admin/payouts/mark-paid", { items: [{ payout_id: p.id, reference }] }); void refresh(); }} />
            )}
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
  const { data, isPending, isError, refetch } = useAdmin<AuditRow[]>("audit", "/admin/audit");
  if (isPending) return <Loading />;
  if (isError) return <Failed retry={() => void refetch()} />;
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

const PlatformCodes = () => <CodesPanel base="/admin/promo-codes" who="platform" />;
const PANELS: Record<Exclude<Tab, "Overview">, () => React.JSX.Element> = { Listings, "People verification": Verifications, Reports, Users, Payouts, "Find a listing": PartySearch, Chargebacks: Disputes, Support: SupportInbox, Funnel, Switches: Flags, "Promo codes": PlatformCodes, "Audit log": Audit };

export function AdminPage() {
  const [tab, setTab] = useState<Tab>("Overview");
  const Panel = tab === "Overview" ? null : PANELS[tab];
  return (
    <section className="space-y-4 py-2">
      <h1 className="text-3xl">Admin</h1>
      <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
        {TABS.map((t) => <FilterChip key={t} label={t} active={tab === t} onClick={() => setTab(t)} />)}
      </div>
      {Panel ? <Panel /> : <Overview go={setTab} />}
    </section>
  );
}
