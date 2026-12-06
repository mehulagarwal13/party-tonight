import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { useT } from "../../../i18n";
import { api, ApiError } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";
import type { QuoteOut } from "../../../lib/types";

/** The price the server works out for these seats, with an optional code. Nothing is claimed here. */
export function PricePanel({ tierId, quantity, code, onCode }: { tierId: string; quantity: number; code: string; onCode: (c: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(Boolean(code));
  const [draft, setDraft] = useState(code);
  const q = useQuery({
    queryKey: ["quote", tierId, quantity, code],
    queryFn: () => api<QuoteOut>("/bookings/quote", { method: "POST", body: JSON.stringify({ tier_id: tierId, quantity, promo_code: code || null }) }),
    retry: false,
  });
  const bad = q.error instanceof ApiError && q.error.code === "invalid_promo" ? q.error.message : null;
  const d = bad ? undefined : q.data;
  return (
    <div className="space-y-3 rounded-2xl bg-surface p-4 shadow-soft ring-1 ring-border/60">
      {!open ? (
        <button type="button" onClick={() => setOpen(true)} className="min-h-11 text-sm underline">{t("checkout.haveCode")}</button>
      ) : (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onCode(draft.trim().toUpperCase()); }}>
          <input aria-label={t("checkout.code")} placeholder={t("checkout.code")} value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={20} className="h-11 min-w-0 flex-1 rounded-xl border border-border-strong/40 bg-background px-3 uppercase outline-none focus:border-primary" />
          <Button type="submit" variant="outline" className="h-11">{t("checkout.apply")}</Button>
          {code && <Button type="button" variant="ghost" className="h-11" onClick={() => { setDraft(""); onCode(""); }}>{t("checkout.remove")}</Button>}
        </form>
      )}
      {bad && <p role="alert" className="text-sm text-danger">{bad}</p>}
      {d?.offer_message && <p className="rounded-xl bg-success/10 px-3 py-2 text-sm font-semibold text-success" role="status">⚡ {d.offer_message}</p>}
      {d && (
        <dl className="space-y-1 text-sm" aria-live="polite">
          <div className="flex justify-between"><dt>{t("checkout.tickets")}</dt><dd>{d.offer_paise > 0 ? <><s className="mr-2 text-muted">{formatPrice(d.list_paise)}</s>{formatPrice(d.list_paise - d.offer_paise)}</> : formatPrice(d.list_paise)}</dd></div>
          {d.offer_paise > 0 && <div className="flex justify-between font-medium text-success"><dt>{d.offer_title ?? "Offer"}</dt><dd>−{formatPrice(d.offer_paise)}</dd></div>}
          {d.promo_paise > 0 && <div className="flex justify-between text-success"><dt>{t("checkout.codeApplied", { code: d.code ?? "" })}</dt><dd>−{formatPrice(d.promo_paise)}</dd></div>}
          {d.credit_paise > 0 && <div className="flex justify-between text-success"><dt>{t("checkout.credit")}</dt><dd>−{formatPrice(d.credit_paise)}</dd></div>}
          <div className="flex justify-between"><dt>{t("checkout.fee")}</dt><dd>{formatPrice(d.fee_paise)}</dd></div>
          <div className="flex justify-between border-t border-border pt-1 text-base font-medium"><dt>{t("checkout.total")}</dt><dd>{d.offer_paise > 0 && <s className="mr-2 text-sm font-normal text-muted">{formatPrice(d.original_total_paise)}</s>}{formatPrice(d.total_paise)}</dd></div>
        </dl>
      )}
    </div>
  );
}
