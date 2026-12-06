import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Gift } from "lucide-react";
import { useState } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { Sheet } from "../../../components/ui/Sheet";
import { api, ApiError } from "../../../lib/api";
import { fireConfetti } from "../../../lib/confetti";
import { formatPrice } from "../../../lib/money";
import { fmt, POINTS_KEY, type MyPoints, type RedeemOut } from "../types";

/** Turn points into wallet credit: 10 points = ₹1, from 100 points, up to ₹500 a month. */
export function RedeemSheet({ open, onClose, data }: { open: boolean; onClose: () => void; data: MyPoints }) {
  const qc = useQueryClient();
  const r = data.redeem;
  const [points, setPoints] = useState<number | null>(null);
  const [done, setDone] = useState<RedeemOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const close = () => {
    setDone(null);
    setError(null);
    setPoints(null);
    onClose();
  };
  const redeem = useMutation({
    mutationFn: (p: number) => api<RedeemOut>("/me/points/redeem", { method: "POST", body: JSON.stringify({ points: p }) }),
    onSuccess: (out) => {
      setDone(out);
      fireConfetti();
      void qc.invalidateQueries({ queryKey: POINTS_KEY });
      void qc.invalidateQueries({ queryKey: ["wallet"] });
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not redeem. Try again."),
  });
  const choices = [...new Set([r.min_points, 500, 1000, r.available])].filter((p) => p >= r.min_points && p <= r.available).sort((a, b) => a - b);
  const chosen = points ?? choices[choices.length - 1] ?? 0;
  return (
    <Sheet open={open} onClose={close} title="turn points into credit">
      {done ? (
        <div className="space-y-4 py-4 text-center">
          <div aria-hidden className="mx-auto grid size-16 place-items-center rounded-full bg-accent text-on-accent"><Gift className="size-8" /></div>
          <p role="status" className="font-serif text-3xl">{formatPrice(done.credit_added_paise)} added</p>
          <p className="text-sm text-muted">it is in your wallet and takes up to half off your next ticket. you have {fmt(done.balance)} points left.</p>
          <Button full onClick={close}>done</Button>
        </div>
      ) : r.available === 0 ? (
        <div className="space-y-3 py-4 text-center">
          <p className="text-[15px]">{data.balance < r.min_points ? `you need at least ${fmt(r.min_points)} points to redeem. you have ${fmt(data.balance)}.` : `you have turned in the most you can this month (${formatPrice((r.monthly_cap_points / r.points_per_rupee) * 100)}). it starts again next month.`}</p>
          <Button variant="outline" full onClick={close}>Close</Button>
        </div>
      ) : (
        <div className="space-y-5">
          <p className="text-sm text-muted">{r.points_per_rupee} points = ₹1. you can turn up to {formatPrice((r.monthly_cap_points / r.points_per_rupee) * 100)} a month into credit.</p>
          <div className="flex flex-wrap gap-2" role="group" aria-label="How many points">
            {choices.map((p) => (
              <FilterChip key={p} label={`${fmt(p)}${p === r.available ? " (all)" : ""}`} active={chosen === p} onClick={() => setPoints(p)} />
            ))}
          </div>
          <p className="rounded-2xl bg-background p-4 text-center">
            <span className="font-serif text-3xl">{formatPrice((chosen / r.points_per_rupee) * 100)}</span>
            <span className="block text-sm text-muted">of wallet credit for {fmt(chosen)} points</span>
          </p>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <Button full loading={redeem.isPending} onClick={() => { setError(null); redeem.mutate(chosen); }}>redeem {fmt(chosen)} points</Button>
        </div>
      )}
    </Sheet>
  );
}
