import { useQuery } from "@tanstack/react-query";
import { Flame } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { api } from "../../../lib/api";
import { LevelBadge } from "../../points/components/LevelBadge";
import { fmt, POINTS_KEY, type MyPoints } from "../../points/types";

/** One slim line for the top of the feed: my tier, points, progress to the next tier and the going-out streak. Nothing while signed out or loading. */
export function MiniLevel() {
  const { user } = useAuth();
  const { data } = useQuery({ queryKey: POINTS_KEY, queryFn: () => api<MyPoints>("/me/points"), enabled: !!user, staleTime: 30_000, retry: false });
  if (!user || !data) return null;
  return (
    <Link to="/leaderboard" aria-label={`${data.level.name}, ${fmt(data.balance)} points`} className="press flex min-h-14 items-center gap-3 rounded-2xl bg-surface px-3 py-2 shadow-soft ring-1 ring-border/60">
      <LevelBadge level={data.level} size="sm" />
      <span className="min-w-0 flex-1 space-y-1">
        <span className="block text-sm font-semibold leading-none">{fmt(data.balance)} <span className="font-normal text-muted">pts</span></span>
        <ProgressBar value={data.progress_pct} max={100} label="Progress to the next tier" className="!h-1.5" />
      </span>
      {data.streak.weeks > 0 && <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-sun px-2.5 py-1 text-xs font-bold text-black"><Flame aria-hidden className="size-3.5 fill-current" />{data.streak.weeks}</span>}
    </Link>
  );
}
