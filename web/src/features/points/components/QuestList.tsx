import { useQuery } from "@tanstack/react-query";
import { Check, Flame, Target } from "lucide-react";
import { useAuth } from "../../../app/auth";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { POINTS_KEY, type MyPoints } from "../types";

const resetsIn = (iso: string): string => {
  const days = Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000));
  return days <= 1 ? "resets tomorrow" : `resets in ${days} days`;
};

/** This month's quests and the going-out streak, each with a progress bar and the bonus it pays. */
export function QuestList({ className = "" }: { className?: string }) {
  const { user } = useAuth();
  const { data, isPending, isError } = useQuery({ queryKey: POINTS_KEY, queryFn: () => api<MyPoints>("/me/points"), enabled: !!user, staleTime: 30_000 });
  if (!user || isError) return null;
  if (isPending) return <Skeleton className={`h-56 ${className}`} />;
  const s = data.streak;
  return (
    <section aria-label="Quests" className={`space-y-3 ${className}`}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="font-serif text-2xl">this month&apos;s quests</h2>
        <span className="text-xs text-muted">{resetsIn(data.quests_reset_at)}</span>
      </div>
      <ul className="space-y-2">
        <li className="space-y-1.5 rounded-2xl bg-surface p-4 ring-1 ring-border/60">
          <div className="flex items-center justify-between gap-3">
            <p className="flex items-center gap-2 font-medium"><Flame aria-hidden className={`size-5 ${s.weeks > 0 ? "fill-[#ff8a1f] text-[#e35d00]" : "text-muted"}`} />going-out streak</p>
            <span className="text-sm font-semibold">{s.weeks} {s.weeks === 1 ? "week" : "weeks"}</span>
          </div>
          <ProgressBar value={s.next_at ? s.weeks : 1} max={s.next_at ?? 1} label="Weeks towards the next streak bonus" tone="warning" />
          <p className="text-sm text-muted">
            {s.next_at ? `${s.next_at - s.weeks} more ${s.next_at - s.weeks === 1 ? "week" : "weeks"} for +${s.next_bonus} points.` : "you have every streak bonus. keep it going."}{" "}
            {s.weeks > 0 && !s.this_week_done && "go to a party this week to keep it alive."}
          </p>
        </li>
        {data.quests.map((q) => (
          <li key={q.key} className={`space-y-1.5 rounded-2xl p-4 ring-1 ${q.done ? "bg-success/10 ring-success/30" : "bg-surface ring-border/60"}`}>
            <div className="flex items-center justify-between gap-3">
              <p className="flex items-center gap-2 font-medium">
                {q.done ? <Check aria-hidden className="size-5 text-success" /> : <Target aria-hidden className="size-5 text-muted" />}
                {q.title}
              </p>
              <span className="rounded-full bg-accent px-2.5 py-0.5 text-xs font-bold text-on-accent">+{q.bonus}</span>
            </div>
            <ProgressBar value={q.progress} max={q.target} label={q.title} tone={q.done ? "success" : "accent"} />
            <p className="text-sm text-muted">{q.done ? "done. nice one." : `${q.text} (${q.progress} of ${q.target})`}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
