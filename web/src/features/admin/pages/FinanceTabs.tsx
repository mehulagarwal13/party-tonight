import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { components } from "../../../types/api";
import { Empty, Failed, Loading, Row, WithReason, post, useAdmin } from "../kit";

type S = components["schemas"];
const money = (p: number) => (p === 0 ? "₹0" : formatPrice(p));
const field = "h-11 w-full rounded-xl border border-border bg-background px-3 text-base outline-none focus:border-primary";
const err = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");

/** One number on the balance sheet: big figure, plain-words label, one line that says what it means. */
function Figure({ label, paise, hint, tone }: { label: string; paise: number; hint: string; tone?: "good" | "warn" }) {
  return (
    <li className="rounded-2xl border border-border bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className={`text-2xl font-semibold ${tone === "good" ? "text-success" : tone === "warn" ? "text-warning" : ""}`}>{money(paise)}</p>
      <p className="text-xs text-muted">{hint}</p>
    </li>
  );
}

function BalanceSheet({ s }: { s: S["FinanceSummary"] }) {
  const r = s.reconcile;
  return (
    <div className="space-y-3">
      <div role="status" className={`rounded-2xl border p-4 ${r.ok ? "border-success/40 bg-success/10" : "border-danger/40 bg-danger/10"}`}>
        <p className={`font-semibold ${r.ok ? "text-success" : "text-danger"}`}>{r.ok ? "Books reconcile: OK" : `Mismatch of ${money(Math.abs(r.difference_paise))}`}</p>
        <p className="text-sm">
          {r.ok
            ? `Every rupee is accounted for: we hold ${money(r.ledger_held_paise)} for hosts, and the payments, refunds and payouts say the same.`
            : `The payments, refunds and payouts say we should hold ${money(r.expected_held_paise)} for hosts, but the ledger says ${money(r.ledger_held_paise)}. Do not send more money until this is explained.`}
        </p>
      </div>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Figure label="Collected from guests" paise={s.collected_paise} hint="Everything guests paid into the platform account." />
        <Figure label="Refunded to guests" paise={s.refunded_paise + s.chargebacks_paise} hint={s.chargebacks_paise ? `Includes ${money(s.chargebacks_paise)} taken back by banks (chargebacks).` : "Cancellations and refunds."} />
        <Figure label="In escrow" paise={s.escrow_paise} hint="Held for hosts. The party has not been released yet." />
        <Figure label="Owed to hosts" paise={s.owed_to_hosts_paise} hint="Released and waiting to be sent." tone={s.owed_to_hosts_paise > 0 ? "warn" : undefined} />
        <Figure label="Paid to hosts" paise={s.paid_out_paise} hint="Already sent to their UPI ids." />
        <Figure label="Our revenue" paise={s.revenue_paise} hint={`Service fees and commission${s.promo_funded_paise ? `. We also funded ${money(s.promo_funded_paise)} of discounts.` : "."}`} tone="good" />
        <Figure label="TDS withheld" paise={s.withheld_paise} hint="Tax kept back from hosts (section 194-O). It must be paid to the government." />
      </ul>
      <p className="text-sm text-muted">
        Payouts:{" "}
        {Object.entries(s.payouts_by_status).filter(([, v]) => v.count > 0).map(([k, v]) => `${v.count} ${k} (${money(v.paise)})`).join(" · ") || "none yet"}
      </p>
    </div>
  );
}

function PayoutLine({ p, children }: { p: S["FinancePayout"]; children: React.ReactNode }) {
  return (
    <Row>
      <p className="font-medium">{p.party_title} <span className="text-sm text-muted">{p.host}</span></p>
      <p className="text-sm">{money(p.amount_paise)}{p.tds_paise > 0 ? ` (TDS ${money(p.tds_paise)} kept back)` : ""} · {p.status}</p>
      {p.last_error && <p className="break-words text-sm text-danger">{p.last_error}</p>}
      <p className="text-xs text-muted">{p.attempts} attempt{p.attempts === 1 ? "" : "s"}{p.next_attempt_at ? ` · next try ${formatDateTime(p.next_attempt_at)}` : ""}</p>
      {children}
    </Row>
  );
}

function Failures({ s, refresh }: { s: S["FinanceSummary"]; refresh: () => void }) {
  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Failed payouts</h3>
      {s.failed.length === 0 && <Empty what="failed payouts" />}
      {s.failed.length > 0 && <p className="text-sm text-muted">The system retries on its own a few times. After that a payout waits here for you: retry it, or pay by hand in the Payouts tab.</p>}
      <ul className="space-y-3">
        {s.failed.map((p) => (
          <PayoutLine key={p.id} p={p}>
            <WithReason label="Retry" onSend={async (reason) => { await post(`/admin/payouts/${p.id}/retry`, { reason }); refresh(); }} />
          </PayoutLine>
        ))}
      </ul>
    </div>
  );
}

function Approvals({ s, refresh }: { s: S["FinanceSummary"]; refresh: () => void }) {
  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold">Waiting for your approval</h3>
      <p className="text-sm text-muted">Payouts above {money(s.auto_payout_max_paise)} are never sent automatically. Check the party, then approve.</p>
      {s.awaiting_approval.length === 0 && <Empty what="big payouts waiting" />}
      <ul className="space-y-3">
        {s.awaiting_approval.map((p) => (
          <PayoutLine key={p.id} p={p}>
            <WithReason label="Approve" onSend={async (reason) => { await post(`/admin/payouts/${p.id}/approve`, { reason }); refresh(); }} />
          </PayoutLine>
        ))}
      </ul>
    </div>
  );
}

/** How hosts are paid: by hand from a CSV, or by the system. Plain words, because it moves real money. */
function PayoutSettings({ s }: { s: S["FinanceSummary"] }) {
  const qc = useQueryClient();
  const [v, setV] = useState<{ mode?: "auto" | "manual"; ceiling?: string; tds?: string }>({});
  const [saved, setSaved] = useState(false);
  const mode = v.mode ?? (s.payout_mode as "auto" | "manual");
  const ceiling = v.ceiling ?? String(s.auto_payout_max_paise / 100);
  const tds = v.tds ?? String(s.tds_bps / 100);
  const bad = !(Number(ceiling) >= 0 && Number(ceiling) <= 1_000_000 && ceiling.trim() !== "") || !(Number(tds) >= 0 && Number(tds) <= 20 && tds.trim() !== "");
  const edit = (patch: typeof v) => { setSaved(false); setV({ ...v, ...patch }); };
  const save = useMutation({
    mutationFn: () => api("/admin/settings", { method: "PATCH", body: JSON.stringify({ payout_mode: mode, auto_payout_max_paise: Math.round(Number(ceiling) * 100), tds_bps: Math.round(Number(tds) * 100) }) }),
    onSuccess: () => { setSaved(true); setV({}); void qc.invalidateQueries({ queryKey: ["admin"] }); },
  });
  return (
    <form className="max-w-md space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <h3 className="text-lg font-semibold">Payout settings</h3>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">How hosts are paid</legend>
        <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Payout mode">
          {(["manual", "auto"] as const).map((m) => (
            <button key={m} type="button" role="radio" aria-checked={mode === m} onClick={() => edit({ mode: m })} className={`min-h-11 rounded-xl border px-3 py-2 text-sm font-medium ${mode === m ? "border-accent bg-accent text-on-accent" : "border-border bg-surface"}`}>{m === "auto" ? "Automatic" : "By hand"}</button>
          ))}
        </div>
        {mode === "auto" ? (
          <p role="note" className="rounded-xl bg-warning/15 p-3 text-sm">Automatic sends released payouts to hosts' UPI ids every minute, with nobody clicking. Turn it on only after a test payout worked and the payout account has enough balance. Payouts above the limit below still wait for you.</p>
        ) : (
          <p className="text-sm text-muted">By hand: you download the CSV in the Payouts tab, send the money from your bank, and record each reference.</p>
        )}
      </fieldset>
      <label className="block space-y-1 text-sm font-medium">Send automatically up to (₹ per payout)<input type="number" min={0} max={1000000} step="1" inputMode="numeric" value={ceiling} onChange={(e) => edit({ ceiling: e.target.value })} className={field} /></label>
      <p className="-mt-2 text-xs text-muted">A bigger payout waits in "Waiting for your approval". 0 means you approve every payout.</p>
      <label className="block space-y-1 text-sm font-medium">TDS kept back from each payout (%)<input type="number" min={0} max={20} step="0.01" inputMode="decimal" value={tds} onChange={(e) => edit({ tds: e.target.value })} className={field} /></label>
      <p className="-mt-2 text-xs text-muted">Section 194-O. 0 means none. Fixed when a payout is released, so a change affects later payouts only. Ask your accountant for the rate; it cannot go above 20%.</p>
      {save.isError && <p role="alert" className="text-sm text-danger">{err(save.error)}</p>}
      {saved && <p role="status" className="text-sm text-success">Saved.</p>}
      <Button type="submit" loading={save.isPending} disabled={bad || (v.mode === undefined && v.ceiling === undefined && v.tds === undefined)}>Save payout settings</Button>
    </form>
  );
}

export function Finance() {
  const { data, refresh, isPending, isError, refetch } = useAdmin<S["FinanceSummary"]>("finance", "/admin/finance/summary");
  if (isPending) return <Loading />;
  if (isError || !data) return <Failed retry={() => void refetch()} />;
  return (
    <div className="space-y-8">
      <BalanceSheet s={data} />
      <Failures s={data} refresh={refresh} />
      <Approvals s={data} refresh={refresh} />
      <PayoutSettings s={data} />
    </div>
  );
}
