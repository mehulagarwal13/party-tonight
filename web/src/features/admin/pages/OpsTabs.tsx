import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { DisputeOut, FlagOut, FunnelOut, PartyHit, SupportInboxRow } from "../../../lib/types";

const Row = ({ children }: { children: React.ReactNode }) => <li className="space-y-2 rounded-2xl border border-border bg-surface p-4">{children}</li>;
const Empty = ({ what }: { what: string }) => <p className="py-8 text-center text-muted">No {what}.</p>;
const Loading = () => <div className="space-y-3" aria-busy="true"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>;
const err = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");
const input = "h-11 w-full rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary";
const send = (path: string, method: string, body?: object) => api(path, { method, body: body ? JSON.stringify(body) : undefined });

/** Find any listing, whatever its status. */
export function PartySearch() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const res = useQuery({ queryKey: ["admin", "search", q, status], queryFn: () => api<PartyHit[]>(`/admin/parties-search?q=${encodeURIComponent(q)}${status ? `&status=${status}` : ""}`) });
  return (
    <div className="space-y-4">
      <input aria-label="Search listings" placeholder="Title, area, host name or @username" value={q} onChange={(e) => setQ(e.target.value)} className={input} />
      <div className="flex flex-wrap gap-2">{["", "draft", "in_review", "live", "completed", "cancelled", "rejected"].map((s) => <FilterChip key={s} label={s ? s.replace("_", " ") : "Any status"} active={status === s} onClick={() => setStatus(s)} />)}</div>
      {res.isPending ? <Loading /> : res.data?.length === 0 ? <Empty what="listings found" /> : (
        <ul className="space-y-2">{res.data?.map((p) => (
          <Row key={p.id}><p className="font-medium">{p.title} <span className="rounded-full bg-border px-2 py-0.5 text-xs font-normal">{p.status.replace("_", " ")}</span></p><p className="text-sm text-muted">@{p.host_username} · {formatDateTime(p.start_at)}{p.area_label ? ` · ${p.area_label}` : ""}</p>{p.slug && p.status === "live" && <a href={`/p/${p.slug}`} target="_blank" rel="noreferrer" className="text-sm underline">Open the public page</a>}</Row>
        ))}</ul>
      )}
    </div>
  );
}

/** Chargebacks: what needs an answer, and by when. Evidence is sent in the payment gateway's own dashboard. */
export function Disputes() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "disputes"], queryFn: () => api<DisputeOut[]>("/admin/disputes") });
  const [note, setNote] = useState<Record<string, string>>({});
  const settle = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => send(`/admin/disputes/${id}/resolve`, "POST", { status, note: note[id] ?? "" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["admin", "disputes"] }),
  });
  const [booking, setBooking] = useState(""); const [amount, setAmount] = useState(""); const [reason, setReason] = useState("");
  const log = useMutation({
    mutationFn: () => send("/admin/disputes", "POST", { booking_id: booking.trim(), amount_paise: Math.round(Number(amount) * 100), reason }),
    onSuccess: () => { setBooking(""); setAmount(""); setReason(""); void qc.invalidateQueries({ queryKey: ["admin", "disputes"] }); },
  });
  return (
    <div className="space-y-5">
      <p className="text-sm text-muted">While a chargeback is open, that party's payout waits. Send your evidence in the payment gateway's dashboard, then mark the result here.</p>
      {q.isPending ? <Loading /> : q.data?.length === 0 ? <Empty what="chargebacks" /> : (
        <ul className="space-y-3">{q.data?.map((d) => (
          <Row key={d.id}>
            <p className="font-medium">{formatPrice(d.amount_paise)} · {d.party_title} <span className="rounded-full bg-border px-2 py-0.5 text-xs font-normal">{d.status}</span></p>
            <p className="text-sm text-muted">{d.reason || "No reason given"} · {d.from_gateway ? "from the gateway" : "logged by hand"}{d.respond_by ? ` · respond by ${formatDateTime(d.respond_by)}` : ""}</p>
            {d.note && <p className="text-sm">Note: {d.note}</p>}
            {d.status === "open" && (
              <div className="space-y-2">
                <input aria-label="Note" placeholder="Note (what you sent, or why)" value={note[d.id] ?? ""} onChange={(e) => setNote({ ...note, [d.id]: e.target.value })} className={input} />
                <div className="flex gap-2">{["won", "lost", "closed"].map((s) => <Button key={s} variant="outline" className="h-10 px-4 text-sm" loading={settle.isPending && settle.variables?.id === d.id && settle.variables.status === s} onClick={() => settle.mutate({ id: d.id, status: s })}>Mark {s}</Button>)}</div>
              </div>
            )}
          </Row>
        ))}</ul>
      )}
      {settle.isError && <p role="alert" className="text-sm text-danger">{err(settle.error)}</p>}
      <form className="space-y-2 rounded-2xl border border-border p-4" onSubmit={(e) => { e.preventDefault(); log.mutate(); }}>
        <p className="font-medium">Log a chargeback by hand</p>
        <input aria-label="Booking id" placeholder="Booking id" value={booking} onChange={(e) => setBooking(e.target.value)} className={input} />
        <div className="grid grid-cols-2 gap-2"><input aria-label="Amount in rupees" type="number" min={0} placeholder="Amount ₹" value={amount} onChange={(e) => setAmount(e.target.value)} className={input} /><input aria-label="Reason" placeholder="Reason" value={reason} onChange={(e) => setReason(e.target.value)} className={input} /></div>
        {log.isError && <p role="alert" className="text-sm text-danger">{err(log.error)}</p>}
        <Button type="submit" variant="outline" loading={log.isPending} disabled={!booking.trim() || !amount || reason.length < 3}>Log it</Button>
      </form>
    </div>
  );
}

/** People who wrote to us. */
export function SupportInbox() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("open");
  const list = useQuery({ queryKey: ["admin", "support", status], queryFn: () => api<SupportInboxRow[]>(`/admin/support${status ? `?status=${status}` : ""}`) });
  const [openId, setOpenId] = useState<string | null>(null);
  const one = useQuery({ queryKey: ["admin", "support-one", openId], queryFn: () => api<SupportInboxRow>(`/admin/support/${openId}`), enabled: !!openId });
  const [text, setText] = useState("");
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["admin", "support"] }); void qc.invalidateQueries({ queryKey: ["admin", "support-one", openId] }); };
  const reply = useMutation({ mutationFn: () => send(`/admin/support/${openId}/reply`, "POST", { text }), onSuccess: () => { setText(""); refresh(); } });
  const close = useMutation({ mutationFn: () => send(`/admin/support/${openId}/close`, "POST"), onSuccess: () => { setOpenId(null); refresh(); } });
  return (
    <div className="space-y-4">
      <div className="flex gap-2">{["open", "answered", "closed", ""].map((s) => <FilterChip key={s} label={s || "All"} active={status === s} onClick={() => { setStatus(s); setOpenId(null); }} />)}</div>
      {list.isPending ? <Loading /> : list.data?.length === 0 ? <Empty what="messages" /> : (
        <ul className="space-y-2">{list.data?.map((t) => (
          <Row key={t.id}>
            <button type="button" className="block w-full text-left" onClick={() => setOpenId(openId === t.id ? null : t.id)}>
              <p className="font-medium">{t.subject} <span className="rounded-full bg-border px-2 py-0.5 text-xs font-normal">{t.category} · {t.status}</span></p>
              <p className="text-sm text-muted">{t.person} · {formatDateTime(t.updated_at)}</p>
            </button>
            {openId === t.id && one.data && (
              <div className="space-y-3 border-t border-border pt-3">
                <ul className="space-y-2">{one.data.messages.map((m, i) => <li key={i} className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${m.from_staff ? "ml-auto bg-primary text-on-primary" : "bg-background"}`}>{m.text}</li>)}</ul>
                {one.data.booking_id && <p className="text-xs text-muted">About booking {one.data.booking_id}</p>}
                {t.status !== "closed" && (<>
                  <textarea aria-label="Your reply" rows={3} value={text} onChange={(e) => setText(e.target.value)} className="w-full rounded-xl border border-border bg-background p-3 text-base outline-none focus:border-primary" />
                  {reply.isError && <p role="alert" className="text-sm text-danger">{err(reply.error)}</p>}
                  <div className="flex gap-2"><Button loading={reply.isPending} disabled={text.trim().length < 2} onClick={() => reply.mutate()}>Send reply</Button><Button variant="outline" loading={close.isPending} onClick={() => close.mutate()}>Close</Button></div>
                </>)}
              </div>
            )}
          </Row>
        ))}</ul>
      )}
    </div>
  );
}

/** Switch features off in a minute, or open them to a share of people. */
export function Flags() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "flags"], queryFn: () => api<FlagOut[]>("/admin/flags") });
  const save = useMutation({
    mutationFn: (f: FlagOut) => send(`/admin/flags/${f.key}`, "PUT", { enabled: f.enabled, rollout_percent: f.rollout_percent, note: f.note }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["admin", "flags"] }); void qc.invalidateQueries({ queryKey: ["flags"] }); },
  });
  if (q.isPending) return <Loading />;
  return (
    <ul className="space-y-3">
      {q.data?.map((f) => (
        <Row key={f.key}>
          <div className="flex items-center justify-between gap-3">
            <p className="font-mono font-medium">{f.key}</p>
            <button type="button" role="switch" aria-checked={f.enabled} aria-label={`${f.key} on`} onClick={() => save.mutate({ ...f, enabled: !f.enabled })} className={`h-8 w-14 rounded-full p-1 transition ${f.enabled ? "bg-success" : "bg-border-strong/50"}`}><span className={`block size-6 rounded-full bg-white transition ${f.enabled ? "translate-x-6" : ""}`} /></button>
          </div>
          <label className="block text-sm text-muted">Shown to {f.rollout_percent}% of signed-in people
            <input type="range" min={0} max={100} step={5} value={f.rollout_percent} onChange={(e) => save.mutate({ ...f, rollout_percent: Number(e.target.value) })} className="mt-1 w-full accent-[var(--primary)]" />
          </label>
        </Row>
      ))}
      {save.isError && <p role="alert" className="text-sm text-danger">{err(save.error)}</p>}
    </ul>
  );
}

/** How far newly joined people get, counted from real data. */
export function Funnel() {
  const [days, setDays] = useState(30);
  const q = useQuery({ queryKey: ["admin", "funnel", days], queryFn: () => api<FunnelOut>(`/admin/funnel?days=${days}`) });
  const bars = (steps: { step: string; people: number }[]) => {
    const top = Math.max(1, steps[0]?.people ?? 1);
    return (
      <ul className="space-y-2">{steps.map((s, i) => (
        <li key={s.step} className="space-y-1">
          <div className="flex justify-between text-sm"><span>{s.step}</span><span className="font-medium">{s.people}{i > 0 && steps[0].people > 0 ? <span className="ml-2 font-normal text-muted">{Math.round((s.people / top) * 100)}%</span> : null}</span></div>
          <div className="h-2.5 overflow-hidden rounded-full bg-border"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(2, (s.people / top) * 100)}%` }} /></div>
        </li>
      ))}</ul>
    );
  };
  return (
    <div className="space-y-5">
      <div className="flex gap-2">{[7, 30, 90].map((d) => <FilterChip key={d} label={`Last ${d} days`} active={days === d} onClick={() => setDays(d)} />)}</div>
      {q.isPending ? <Loading /> : q.data && (
        <>
          <section className="space-y-3 rounded-2xl border border-border bg-surface p-4"><h2 className="font-serif text-xl">People who joined</h2>{bars(q.data.guests)}</section>
          <section className="space-y-3 rounded-2xl border border-border bg-surface p-4"><h2 className="font-serif text-xl">Of them, hosting</h2>{bars(q.data.hosts)}</section>
          <section className="grid grid-cols-3 gap-3 text-center">{[["Party page views", q.data.party_views], ["Bookings started", q.data.bookings_started], ["Bookings paid", q.data.bookings_paid]].map(([l, v]) => <div key={l as string} className="rounded-2xl bg-surface p-3 shadow-soft ring-1 ring-border/60"><p className="font-serif text-2xl">{v as number}</p><p className="text-xs text-muted">{l}</p></div>)}</section>
        </>
      )}
    </div>
  );
}
