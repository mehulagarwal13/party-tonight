import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api, ApiError } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { downloadFile } from "../../../lib/download";
import { formatPrice } from "../../../lib/money";
import type { Earnings } from "../../../lib/types";

/** Finished parties in an Indian financial year (April to March), with what each one paid. */
export function EarningsPage() {
  const now = new Date();
  const [fy, setFy] = useState(now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1);
  const q = useQuery({ queryKey: ["earnings", fy], queryFn: () => api<Earnings>(`/host/earnings?fy=${fy}`) });
  const [error, setError] = useState<string | null>(null);
  const e = q.data;
  return (
    <section className="mx-auto max-w-2xl space-y-5 py-2">
      <Link to="/host" className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text"><ArrowLeft aria-hidden className="size-4" />Host</Link>
      <h1 className="text-3xl md:text-4xl">Earnings</h1>
      <div className="flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium">Financial year
          <select value={fy} onChange={(ev) => setFy(Number(ev.target.value))} className="ml-2 h-11 rounded-xl border border-border-strong/40 bg-background px-3">
            {[0, 1, 2].map((i) => { const y = (now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1) - i; return <option key={y} value={y}>{y}-{String(y + 1).slice(2)}</option>; })}
          </select>
        </label>
        <Button variant="outline" onClick={() => downloadFile(`/host/earnings.csv?fy=${fy}`, `earnings-${fy}-${String(fy + 1).slice(2)}.csv`).catch((x) => setError(x instanceof ApiError ? x.message : "Could not download."))}><Download aria-hidden className="size-4" />Download CSV</Button>
      </div>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {q.isPending && <Skeleton className="h-40" />}
      {e && (
        <>
          <dl className="grid grid-cols-2 gap-3">
            {[["Ticket money", e.ticket_paise], ["Our commission", e.commission_paise], ["Discounts we paid", e.platform_topup_paise], ["Net to you", e.net_paise]].map(([l, v]) => (
              <div key={l as string} className="rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60"><dt className="text-sm text-muted">{l}</dt><dd className="font-serif text-2xl">{formatPrice(v as number)}</dd></div>
            ))}
          </dl>
          {e.rows.length === 0 ? <p className="py-8 text-center text-muted">No finished parties in {e.fy_label}.</p> : (
            <ul className="space-y-2.5">
              {e.rows.map((r) => (
                <li key={r.party_id} className="space-y-1 rounded-2xl border border-border bg-surface p-4 text-sm">
                  <p className="font-medium">{r.title} <span className="font-normal text-muted">· {formatDateTime(r.date)}</span></p>
                  <p className="text-muted">{r.seats} seats · tickets {formatPrice(r.ticket_paise)} · commission {formatPrice(r.commission_paise)}{r.platform_topup_paise ? ` · we added ${formatPrice(r.platform_topup_paise)}` : ""}{r.tds_paise ? ` · TDS withheld ${formatPrice(r.tds_paise)}` : ""}</p>
                  <p>Net {formatPrice(r.net_paise)} · {r.payout_status === "paid" ? `paid${r.reference ? ` (ref ${r.reference})` : ""}` : r.payout_status === "processing" ? "being sent" : r.payout_status === "failed" ? "we are on it" : r.payout_status}</p>
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-muted">This is a record of what the platform paid you, to help with your own accounts. Tax on your income is your responsibility; ask a chartered accountant how GST and income tax apply to you.</p>
        </>
      )}
    </section>
  );
}
