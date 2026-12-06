import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Trophy } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { art } from "../tierArt";
import { fmt, POINTS_KEY, type MyPoints } from "../types";
import { LevelBadge } from "./LevelBadge";
import { LevelUpCelebration } from "./LevelUp";
import { StreakBadge } from "./StreakBadge";

/** A compact card for any screen: tier, points, streak, progress to the next tier and rank. Opens the leaderboard.
 *  It also shows the level-up celebration the first time a new tier is seen. */
export function PointsCard({ className = "" }: { className?: string }) {
  const { user } = useAuth();
  const { data, isPending, isError } = useQuery({ queryKey: POINTS_KEY, queryFn: () => api<MyPoints>("/me/points"), enabled: !!user, staleTime: 30_000 });
  if (!user || isError) return null;
  if (isPending) return <Skeleton className={`h-36 ${className}`} />;
  const next = data.next_level;
  const a = art(data.level.key);
  return (
    <>
      <LevelUpCelebration data={data} />
      <Link to="/leaderboard" aria-label="Your points and the leaderboard" className={`press block space-y-3 rounded-3xl p-5 shadow-soft ring-1 ring-border/60 ${className}`} style={{ background: `linear-gradient(135deg, ${a.from}, ${a.to})`, color: a.ink }}>
        <div className="flex items-center justify-between gap-3">
          <LevelBadge level={data.level} />
          <span className="inline-flex items-center gap-1 text-sm font-medium">
            <Trophy aria-hidden className="size-4" />
            {data.rank_all ? `rank #${fmt(data.rank_all)}` : "leaderboard"}
            <ChevronRight aria-hidden className="size-4" />
          </span>
        </div>
        <p className="font-serif text-4xl leading-none">
          {fmt(data.balance)} <span className="font-sans text-base font-medium opacity-75">points</span>
        </p>
        <div className="space-y-1.5">
          <ProgressBar value={data.progress_pct} max={100} label="Progress to the next tier" />
          <p className="text-sm opacity-80">{next ? `${fmt(data.points_to_next)} more to unlock ${next.name}` : "you have every card. legend."}</p>
        </div>
        {data.streak.weeks > 0 && <StreakBadge streak={data.streak} />}
      </Link>
    </>
  );
}
