import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Printer } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Button } from "../../../components/ui/Button";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { formatDateTime } from "../../../lib/datetime";
import { formatPrice } from "../../../lib/money";
import type { Receipt } from "../../../lib/types";

const Line = ({ label, value, strong, good }: { label: string; value: string; strong?: boolean; good?: boolean }) => (
  <div className={`flex justify-between gap-4 ${strong ? "border-t border-border pt-2 text-base font-medium" : ""} ${good ? "text-success" : ""}`}><dt>{label}</dt><dd>{value}</dd></div>
);

/** What was charged, what was refunded and where each refund is. "Print" saves it as a PDF. */
export function ReceiptPage() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["receipt", id], queryFn: () => api<Receipt>(`/me/bookings/${id}/receipt`), retry: false });
  const r = q.data;
  if (q.isPending) return <Skeleton className="mt-6 h-72" />;
  if (!r) return <p className="py-16 text-center text-muted">Receipt not found.</p>;
  return (
    <section className="mx-auto max-w-xl space-y-5 py-2 print:py-0">
      <Link to={`/tickets/${id}`} className="inline-flex min-h-11 items-center gap-1 text-sm text-muted hover:text-text print:hidden"><ArrowLeft aria-hidden className="size-4" />Ticket</Link>
      <div className="space-y-4 rounded-3xl bg-surface p-6 shadow-soft ring-1 ring-border/60 print:shadow-none print:ring-0">
        <div className="flex items-start justify-between gap-4">
          <div><p className="text-xs font-semibold uppercase tracking-wider text-muted">Receipt</p><h1 className="font-serif text-3xl">{r.number}</h1></div>
          <p className="text-right text-sm text-muted">{r.seller_name}{r.seller_gstin && <><br />GSTIN {r.seller_gstin}</>}</p>
        </div>
        <p className="text-sm">{r.party_title}<br /><span className="text-muted">{formatDateTime(r.start_at)} · hosted by {r.host_first_name}</span></p>
        <dl className="space-y-1.5 text-sm">
          <Line label={`${r.quantity} × ${r.tier_name}`} value={formatPrice(r.list_paise)} />
          {r.discount_paise > 0 && <Line label={r.promo_code && r.credit_used_paise === 0 ? `Code ${r.promo_code}` : "Discount and credit"} value={`−${formatPrice(r.discount_paise)}`} good />}
          <Line label="Platform service fee" value={formatPrice(r.fee_paise)} />
          <Line label="Total" value={formatPrice(r.total_paise)} strong />
          {r.paid_paise > 0 && <Line label={`Paid${r.paid_at ? ` on ${formatDateTime(r.paid_at)}` : ""}`} value={formatPrice(r.paid_paise)} />}
        </dl>
        {r.payment_ref && <p className="text-xs text-muted">Payment reference {r.payment_ref}</p>}
        <p className="text-xs text-muted">{r.seller_gstin ? "Amounts as charged." : "This is a payment receipt. A tax invoice is issued once the platform is registered for GST."}</p>
      </div>
      {r.refunds.length > 0 && (
        <div className="space-y-3 rounded-3xl bg-surface p-6 shadow-soft ring-1 ring-border/60 print:shadow-none print:ring-0">
          <h2 className="font-serif text-2xl">Refunds</h2>
          {r.refunds.map((f) => (
            <div key={f.created_at + f.reason} className="space-y-1 text-sm">
              <p className="flex justify-between font-medium"><span>{formatDateTime(f.created_at)}</span><span>{formatPrice(f.amount_paise)} · {f.status === "processed" ? "sent" : f.status === "pending" ? "on its way" : "retrying"}</span></p>
              <p className="text-muted">{f.note}</p>
            </div>
          ))}
          <p className="text-xs text-muted">Questions? Write to {r.support_email} with {r.number}.</p>
        </div>
      )}
      <Button variant="outline" full onClick={() => window.print()} className="print:hidden"><Printer aria-hidden className="size-4" />Print or save as PDF</Button>
    </section>
  );
}
