import { useQuery } from "@tanstack/react-query";
import { BookOpen, Gift, History, Layers, Share2, Trophy } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { EmptyState } from "../../../components/ui/EmptyState";
import { FilterChip } from "../../../components/ui/FilterChip";
import { LoadError } from "../../../components/ui/LoadError";
import { ProgressBar } from "../../../components/ui/ProgressBar";
import { Sheet } from "../../../components/ui/Sheet";
import { Skeleton } from "../../../components/ui/Skeleton";
import { api } from "../../../lib/api";
import { BoardRow } from "../components/BoardRow";
import { HistorySheet } from "../components/HistorySheet";
import { HowToEarn } from "../components/HowToEarn";
import { LevelBadge } from "../components/LevelBadge";
import { LevelUpCelebration } from "../components/LevelUp";
import { PartyPass } from "../components/PartyPass";
import { Podium } from "../components/Podium";
import { BadgeShelf } from "../components/BadgeShelf";
import { QuestList } from "../components/QuestList";
import { RedeemSheet } from "../components/RedeemSheet";
import { SeasonCard } from "../components/SeasonCard";
import { StreakBadge } from "../components/StreakBadge";
import { TierCarousel } from "../components/TierCarousel";
import { YouBar } from "../components/YouBar";
import { art } from "../tierArt";
import { fmt, POINTS_KEY, type Leaderboard, type MyPoints, type Period, type Scope } from "../types";

const SCOPES: { id: Scope; label: string }[] = [
  { id: "all", label: "everyone" },
  { id: "hosts", label: "hosts" },
  { id: "guests", label: "guests" },
];
const PERIODS: { id: Period; label: string }[] = [
  { id: "week", label: "this week" },
  { id: "month", label: "this month" },
  { id: "all", label: "all time" },
];

function resetsIn(iso: string | null): string | null {
  if (!iso) return null;
  const mins = Math.max(0, Math.round((new Date(iso).getTime() - Date.now()) / 60_000));
  const d = Math.floor(mins / 1440);
  const h = Math.floor((mins % 1440) / 60);
  return d > 0 ? `resets in ${d}d ${h}h` : `resets in ${h}h`;
}

function BoardSkeleton() {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading the leaderboard">
      <Skeleton className="h-64 rounded-[32px]" />
      {Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-16" />)}
    </div>
  );
}

type Sheets = "cards" | "history" | "redeem" | "pass" | "earn" | null;

export function LeaderboardPage() {
  const { user } = useAuth();
  const [scope, setScope] = useState<Scope>("all");
  const [period, setPeriod] = useState<Period>("week");
  const [myCity, setMyCity] = useState(false);
  const [sheet, setSheet] = useState<Sheets>(null);
  const city = myCity ? user?.city ?? null : null;
  const board = useQuery({
    queryKey: ["leaderboard", scope, period, city, user?.id ?? null],
    queryFn: () => api<Leaderboard>(`/leaderboard?scope=${scope}&period=${period}${city ? `&city=${encodeURIComponent(city)}` : ""}`),
    staleTime: 15_000,
  });
  const mine = useQuery({ queryKey: POINTS_KEY, queryFn: () => api<MyPoints>("/me/points"), enabled: !!user, staleTime: 30_000 });
  const data = board.data;
  const close = () => setSheet(null);
  const a = mine.data ? art(mine.data.level.key) : null;
  const next = mine.data?.next_level;
  const reset = data ? resetsIn(data.period_ends_at) : null;
  const outside = !!data?.me?.rank && data.me.rank > data.entries.length;

  return (
    <section className="space-y-5 py-2">
      <div className="flex items-center justify-between gap-3">
        <h1 className="flex items-center gap-2 text-3xl"><Trophy aria-hidden className="size-7" />leaderboard</h1>
        <Button variant="outline" size="sm" onClick={() => setSheet("earn")}><BookOpen aria-hidden className="mr-1.5 size-4" />how to earn</Button>
      </div>

      {mine.data && a && (
        <>
          <LevelUpCelebration data={mine.data} />
          <div className="space-y-3 rounded-3xl p-5 shadow-soft ring-1 ring-border/60" style={{ background: `linear-gradient(135deg, ${a.from}, ${a.to})`, color: a.ink }}>
            <div className="flex flex-wrap items-center gap-2"><LevelBadge level={mine.data.level} /><StreakBadge streak={mine.data.streak} /></div>
            <p className="font-serif text-4xl leading-none">{fmt(mine.data.balance)} <span className="font-sans text-base font-medium opacity-75">points</span></p>
            <div className="space-y-1.5">
              <ProgressBar value={mine.data.progress_pct} max={100} label="Progress to the next tier" />
              <p className="text-sm opacity-80">{next ? `${fmt(mine.data.points_to_next)} more to unlock ${next.name}` : "you have every card. legend."}</p>
            </div>
            <div className="grid grid-cols-4 gap-2 pt-1">
              {([["cards", Layers, "cards"], ["history", History, "history"], ["redeem", Gift, "redeem"], ["pass", Share2, "my pass"]] as const).map(([id, Icon, label]) => (
                <button key={id} type="button" onClick={() => setSheet(id)} className="press flex min-h-14 flex-col items-center justify-center gap-0.5 rounded-2xl bg-white/45 text-xs font-semibold">
                  <Icon aria-hidden className="size-5" />{label}
                </button>
              ))}
            </div>
          </div>
        </>
      )}

      <SeasonCard onShowCity={user?.city ? () => { setMyCity(true); setPeriod("month"); setScope("all"); } : undefined} />

      <div className="space-y-2">
        <div role="tablist" aria-label="Who to rank" className="grid grid-cols-3 gap-1 rounded-full bg-border/50 p-1">
          {SCOPES.map((s) => (
            <button key={s.id} role="tab" aria-selected={scope === s.id} type="button" onClick={() => setScope(s.id)} className={`press min-h-11 rounded-full text-sm font-semibold ${scope === s.id ? "bg-primary text-on-primary shadow-soft" : "text-muted"}`}>{s.label}</button>
          ))}
        </div>
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 pp-hide-scroll">
          {PERIODS.map((p) => <FilterChip key={p.id} label={p.label} active={period === p.id} onClick={() => setPeriod(p.id)} />)}
          {user?.city && <FilterChip label={`in ${user.city}`} active={myCity} onClick={() => setMyCity((v) => !v)} />}
        </div>
        {reset && <p className="text-xs text-muted">{reset}</p>}
      </div>

      {board.isPending && <BoardSkeleton />}
      {board.isError && <LoadError message="could not load the leaderboard." onRetry={() => void board.refetch()} />}
      {data && data.entries.length === 0 && (
        <EmptyState icon={Trophy} title="nobody here yet" text="be the first on the board. go to a party and get checked in.">
          <Link to="/" className="inline-flex min-h-11 items-center rounded-full bg-accent px-5 font-semibold text-on-accent">find a party</Link>
        </EmptyState>
      )}
      {data && data.entries.length > 0 && (
        <>
          <Podium rows={data.entries} />
          <ol className="space-y-2" aria-label="Leaderboard">
            {data.entries.slice(3).map((r) => <BoardRow key={r.username} row={r} />)}
          </ol>
          {outside && (
            <div className="space-y-2">
              <p aria-hidden className="text-center text-muted">⋯</p>
              <ol className="space-y-2" aria-label="People near you">
                {data.around.map((r) => <BoardRow key={r.username} row={r} />)}
              </ol>
            </div>
          )}
        </>
      )}

      {mine.data && <QuestList />}
      {mine.data && <BadgeShelf data={mine.data} />}

      <div className="pointer-events-none sticky bottom-[calc(max(0.75rem,env(safe-area-inset-bottom))+4.25rem)] z-20 md:bottom-4">
        <YouBar signedIn={!!user} board={data} level={mine.data?.level} hidden={!!mine.data?.hidden} onOpen={() => setSheet("history")} />
      </div>

      <HowToEarn open={sheet === "earn"} onClose={close} />
      {mine.data && (
        <>
          <HistorySheet open={sheet === "history"} onClose={close} data={mine.data} />
          <RedeemSheet open={sheet === "redeem"} onClose={close} data={mine.data} />
          <Sheet open={sheet === "cards"} onClose={close} title="your cards">
            <TierCarousel tiers={mine.data.tiers} lifetime={mine.data.lifetime} />
          </Sheet>
          <Sheet open={sheet === "pass"} onClose={close} title="my party pass">
            <PartyPass />
          </Sheet>
        </>
      )}
    </section>
  );
}
