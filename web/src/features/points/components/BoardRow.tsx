import { MapPin } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { fmt, type LeaderRow } from "../types";
import { LevelBadge } from "./LevelBadge";

/** One person on the board: rank, face, name, level and points. The signed-in person's own row is tinted. */
export function BoardRow({ row }: { row: LeaderRow }) {
  return (
    <li>
      <Link to={`/u/${row.username}`} className={`press flex min-h-16 items-center gap-3 rounded-2xl px-3 py-2 ${row.is_me ? "bg-accent/25 ring-1 ring-accent" : "bg-surface ring-1 ring-border/50"}`}>
        <span className="w-9 shrink-0 text-center font-serif text-lg text-muted">{row.rank}</span>
        <Avatar url={row.photo_url} name={row.username} size={44} />
        <div className="min-w-0 flex-1 space-y-0.5">
          <p className="truncate font-medium">{row.is_me ? `${row.username} (you)` : row.username}</p>
          <div className="flex items-center gap-2">
            <LevelBadge level={row.level} size="sm" />
            {row.city && <span className="inline-flex min-w-0 items-center gap-0.5 truncate text-xs text-muted"><MapPin aria-hidden className="size-3 shrink-0" />{row.city}</span>}
          </div>
        </div>
        <span className="shrink-0 text-right font-serif text-xl">{fmt(row.points)}</span>
      </Link>
    </li>
  );
}
