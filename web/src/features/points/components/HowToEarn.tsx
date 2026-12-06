import { Sheet } from "../../../components/ui/Sheet";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../../lib/api";
import { useAuth } from "../../../app/auth";
import { LevelBadge } from "./LevelBadge";
import type { MyPoints } from "../types";

/** How points are earned, and what the levels are. The earning list comes from the server, so it can never drift from the real rules. */
export function HowToEarn({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const mine = useQuery({ queryKey: ["points"], queryFn: () => api<MyPoints>("/me/points"), enabled: !!user && open });
  return (
    <Sheet open={open} onClose={onClose} title="how to earn points">
      <div className="space-y-5">
        {mine.data ? (
          <ul className="space-y-3">
            {mine.data.earn_more.map((e) => (
              <li key={e.title} className="flex items-start gap-3">
                <span className="grid h-9 min-w-12 shrink-0 place-items-center rounded-full bg-accent px-2 text-sm font-bold text-on-accent">+{e.points}</span>
                <span className="text-[15px]"><span className="block font-medium">{e.title}</span><span className="text-muted">{e.text}</span></span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">go to parties, host great ones, invite friends and write reviews. sign in to see exactly what each is worth.</p>
        )}
        {mine.data && (
          <div className="space-y-2">
            <h3 className="font-serif text-xl">the tiers</h3>
            <ul className="flex flex-wrap gap-2">
              {mine.data.tiers.map((t) => (
                <li key={t.key} className="flex items-center gap-1.5 text-sm"><LevelBadge level={t} size="sm" /><span className="text-muted">{t.min_points}+</span></li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-sm text-muted">points land a minute or two after a party ends. cancelled or taken-down parties, and tickets that were fully refunded, earn nothing. 10 points = ₹1 of credit.</p>
      </div>
    </Sheet>
  );
}
