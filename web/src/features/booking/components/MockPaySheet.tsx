import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { api, ApiError } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";

/**
 * Stands in for the payment provider's checkout while we run on the free test gateway.
 * It never marks anything paid itself: it asks the dev endpoint to send the same signed event a real
 * provider would, and the booking is confirmed only by that webhook. A real provider replaces this file.
 */
export function MockPaySheet({ orderId, amountPaise, onDone, onCancel }: { orderId: string; amountPaise: number; onDone: () => void; onCancel: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false); // one payment per sheet: a second tap does nothing
  const pay = useMutation({
    mutationFn: (outcome: "success" | "fail") => api(`/dev/mock-pay/${orderId}?outcome=${outcome}`, { method: "POST" }),
    onSuccess: (_d, outcome) => {
      if (outcome === "success") setSent(true);
      onDone();
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "The test gateway is not available."),
  });
  return (
    <div role="dialog" aria-label="Test payment" className="space-y-3 rounded-2xl border-2 border-primary bg-surface p-4">
      <p className="font-serif text-xl">Test payment</p>
      <p className="text-sm text-muted">This is the free test gateway. No real money moves.</p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      <Button full loading={pay.isPending} disabled={sent} onClick={() => pay.mutate("success")}>Pay {formatPrice(amountPaise)}</Button>
      <div className="flex gap-3">
        <Button variant="outline" disabled={sent || pay.isPending} onClick={() => pay.mutate("fail")}>Make it fail</Button>
        <Button variant="ghost" disabled={sent} onClick={onCancel}>Close</Button>
      </div>
    </div>
  );
}
