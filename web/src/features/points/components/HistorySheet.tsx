import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Sheet } from "../../../components/ui/Sheet";
import { api } from "../../../lib/api";
import { fmt, POINTS_KEY, type MyPoints } from "../types";

/** What I have earned and spent, in plain words, and the one privacy switch: show me on the leaderboard or not. */
export function HistorySheet({ open, onClose, data }: { open: boolean; onClose: () => void; data: MyPoints }) {
  const qc = useQueryClient();
  const toggle = useMutation({
    mutationFn: (hidden: boolean) => api("/me/points/visibility", { method: "PUT", body: JSON.stringify({ hidden }) }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: POINTS_KEY });
      void qc.invalidateQueries({ queryKey: ["leaderboard"] });
    },
  });
  return (
    <Sheet open={open} onClose={onClose} title="your points">
      <div className="space-y-4">
        <p className="text-sm text-muted">{fmt(data.lifetime)} earned in total. spending points never lowers your tier.</p>
        <label className="flex min-h-11 items-center justify-between gap-3 rounded-2xl bg-background px-4 py-2">
          <span className="text-sm">
            <span className="block font-medium">show me on the leaderboard</span>
            <span className="text-muted">just your username, photo, tier and city.</span>
          </span>
          <input type="checkbox" role="switch" className="size-6 accent-[var(--accent)]" checked={!data.hidden} disabled={toggle.isPending} onChange={(e) => toggle.mutate(!e.target.checked)} />
        </label>
        {data.history.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">nothing yet. go to a party and get checked in at the door.</p>
        ) : (
          <ul className="divide-y divide-border/60">
            {data.history.map((h, i) => (
              <li key={`${h.earned_at}-${i}`} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="truncate text-[15px]">{h.label}</p>
                  <p className="text-xs text-muted">{new Date(h.earned_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</p>
                </div>
                <span className={`shrink-0 font-serif text-xl ${h.points < 0 ? "text-muted" : "text-success"}`}>{h.points > 0 ? "+" : ""}{fmt(h.points)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Sheet>
  );
}
