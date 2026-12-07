import { Award, Crown, Flame, Lock, Megaphone, PartyPopper, Sparkles, Star, Target, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "../../../app/auth";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { fireConfetti } from "../../../lib/confetti";
import type { MyPoints } from "../types";

const ICONS: Record<string, typeof Award> = {
  first_night: PartyPopper, regular: Star, party_animal: Sparkles, host_debut: Megaphone, super_host: Crown,
  critic: Award, connector: Users, on_a_roll: Flame, quest_master: Target,
};

/** Badges kept for good, with progress on the locked ones. One newly earned since the last visit on this
 *  device gets a "new" tag and confetti, once; the first ever look just remembers what was earned. */
export function BadgeShelf({ data }: { data: MyPoints }) {
  const { user } = useAuth();
  const key = `pp-badges-${user?.id}`;
  const earned = data.badges.filter((b) => b.earned).map((b) => b.key);
  const [seen] = useState<string[] | null>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? (JSON.parse(raw) as string[]) : null;
    } catch {
      return null;
    }
  });
  const fresh = seen ? earned.filter((k) => !seen.includes(k)) : [];
  const stamp = earned.join(",");
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(stamp ? stamp.split(",") : []));
    } catch {
      /* private mode: no memory, no harm */
    }
  }, [key, stamp]);
  const hasFresh = fresh.length > 0;
  useEffect(() => {
    if (hasFresh) fireConfetti();
  }, [hasFresh]);

  return (
    <section aria-label="Badges" className="space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-serif text-2xl">badges</h2>
        <span className="text-xs text-muted">{earned.length} of {data.badges.length} earned</span>
      </div>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {data.badges.map((b) => {
          const Icon = b.earned ? (ICONS[b.key] ?? Award) : Lock;
          return (
            <li key={b.key} className={`relative space-y-1.5 rounded-2xl p-3 ring-1 ${b.earned ? "bg-accent/10 ring-accent/40" : "bg-surface ring-border/60"}`}>
              {fresh.includes(b.key) && <span className="absolute right-2 top-2 rounded-full bg-accent px-2 py-0.5 text-[10px] font-bold text-on-accent">new</span>}
              <Icon aria-hidden className={`size-6 ${b.earned ? "text-accent" : "text-muted"}`} />
              <p className="font-medium leading-tight">{b.title}</p>
              <p className="text-xs text-muted">{b.text}</p>
              {!b.earned && <ProgressBar value={b.progress} max={b.target} label={`${b.title}: ${b.progress} of ${b.target}`} tone="accent" />}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
