import { useQuery } from "@tanstack/react-query";
import { Trophy } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../../app/auth";
import { Avatar } from "../../../components/ui/Avatar";
import { api } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";
import type { components } from "../../../types/api";

type Season = components["schemas"]["SeasonOut"];
const MEDALS = ["🥇", "🥈", "🥉"];

const daysLeft = (iso: string): string => {
  const days = Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000));
  return days <= 1 ? "ends tonight" : `${days} days left`;
};

/** This month's city season: what the top 3 win, how long is left, and last month's winners. */
export function SeasonCard({ onShowCity }: { onShowCity?: () => void }) {
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["season", user?.id ?? null], queryFn: () => api<Season>("/leaderboard/season"), staleTime: 60_000 });
  if (!q.data) return null;
  const s = q.data;
  if (!s.city) {
    return user ? (
      <p className="rounded-2xl bg-surface p-4 text-sm ring-1 ring-border/60">
        <Trophy aria-hidden className="mr-1 inline size-4 text-accent" />
        every month the top 3 in each city win wallet credit. <Link to="/me/edit" className="font-medium underline">add your city</Link> to join.
      </p>
    ) : null;
  }
  const open = s.players < s.min_players;
  return (
    <section aria-label={`${s.city} season`} className="space-y-3 rounded-3xl bg-gradient-to-br from-accent/20 to-coral/20 p-4 ring-1 ring-accent/30">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="flex items-center gap-2 font-serif text-2xl"><Trophy aria-hidden className="size-5 text-accent" />{s.city.toLowerCase()} season</h2>
        <span className="text-xs text-muted">{s.month} · {daysLeft(s.ends_at)}</span>
      </div>
      <ul className="grid grid-cols-3 gap-2 text-center">
        {s.prizes.map((p, i) => (
          <li key={i} className="rounded-2xl bg-surface/80 p-2">
            <p aria-hidden className="text-2xl">{MEDALS[i]}</p>
            <p className="font-semibold">{formatPrice(p)}</p>
            <p className="text-xs text-muted">credit</p>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted">
        top 3 in {s.city} this month win, with at least {s.min_points} points. verified people only.{" "}
        {open ? `${s.min_players - s.players} more ${s.min_players - s.players === 1 ? "player" : "players"} needed for prizes.` : `${s.players} playing.`}
        {onShowCity && <> <button type="button" onClick={onShowCity} className="font-medium underline">see the {s.city} board</button></>}
      </p>
      {s.winners.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted">{s.last_month} winners</p>
          <ul className="flex flex-wrap gap-3">
            {s.winners.map((w) => (
              <li key={w.rank}>
                <Link to={`/u/${w.username}`} className="flex items-center gap-2 text-sm">
                  <span aria-hidden>{MEDALS[w.rank - 1]}</span><Avatar url={w.photo_url} name={w.username} size={28} />@{w.username}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
