import { Loader2, Lock } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import type { PayOut } from "../../../lib/types";

type Razorpay = { open: () => void; on: (event: string, cb: (r: { error?: { description?: string } }) => void) => void };
declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => Razorpay;
  }
}

const SCRIPT = "https://checkout.razorpay.com/v1/checkout.js";

function loadScript(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${SCRIPT}"]`);
    const tag = existing ?? Object.assign(document.createElement("script"), { src: SCRIPT, async: true });
    tag.addEventListener("load", () => resolve());
    tag.addEventListener("error", () => reject(new Error("Could not load the payment window.")));
    if (!existing) document.head.appendChild(tag);
  });
}

/**
 * Razorpay's own payment window (cards, UPI, netbanking). It never touches card details itself.
 * Finishing it does NOT confirm anything here: the booking is confirmed only by Razorpay's signed
 * message to our server, and the page keeps checking until that arrives.
 */
export function RazorpaySheet({ order, onDone, onCancel }: { order: PayOut; onDone: () => void; onCancel: () => void }) {
  const { user } = useAuth();
  const [state, setState] = useState<"loading" | "open" | "closed" | "failed">("loading");
  const [error, setError] = useState<string | null>(null);
  const opened = useRef(false);

  const open = useCallback(async () => {
    setError(null);
    setState("loading");
    try {
      await loadScript();
      const rzp = new window.Razorpay!({
        key: order.key_id,
        order_id: order.order_id,
        amount: order.amount_paise,
        currency: "INR",
        name: "Project Party",
        description: "Party ticket",
        prefill: { name: user?.full_name, email: user?.email },
        theme: { color: "#111111" },
        handler: () => onDone(),
        modal: { ondismiss: () => setState("closed") },
      });
      rzp.on("payment.failed", (r) => {
        setError(r.error?.description ?? "The payment did not go through.");
        setState("failed");
      });
      rzp.open();
      setState("open");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not open the payment window.");
      setState("failed");
    }
  }, [order, user, onDone]);

  useEffect(() => {
    if (!opened.current) {
      opened.current = true; // open once on arrival; StrictMode runs effects twice in dev
      void open();
    }
  }, [open]);

  return (
    <div role="dialog" aria-label="Payment" className="space-y-3 rounded-3xl bg-surface p-5 shadow-soft ring-1 ring-border/60">
      <p className="flex items-center gap-2 font-serif text-xl"><Lock aria-hidden className="size-5" />Secure payment</p>
      {state === "loading" && <p className="flex items-center gap-2 text-sm text-muted"><Loader2 aria-hidden className="size-4 animate-spin" />Opening the payment window…</p>}
      {state === "open" && <p className="text-sm text-muted">Finish paying in the window. Keep this page open.</p>}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {(state === "closed" || state === "failed") && (
        <div className="flex gap-3">
          <Button full onClick={() => { opened.current = true; void open(); }}>{state === "failed" ? "Try again" : "Open payment window"}</Button>
          <Button variant="ghost" onClick={onCancel}>Back</Button>
        </div>
      )}
    </div>
  );
}
