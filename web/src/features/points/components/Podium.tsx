import { Crown } from "lucide-react";
import { Link } from "react-router-dom";
import { Avatar } from "../../../components/ui/Avatar";
import { fmt, type LeaderRow } from "../types";
import { LevelBadge } from "./LevelBadge";

const MEDAL = ["#f5c542", "#c4c9d1", "#d08c4f"]; // gold, silver, bronze
const HEIGHT = ["h-28", "h-20", "h-14"];

function Place({ row, index }: { row: LeaderRow; index: number }) {
  const first = index === 0;
  return (
    <Link to={`/u/${row.username}`} className="press flex min-w-0 flex-1 basis-0 flex-col items-center gap-1 text-center" aria-label={`Number ${row.rank}, ${row.username}, ${fmt(row.points)} points`}>
      <div className="relative">
        {first && <Crown aria-hidden className="absolute -top-6 left-1/2 size-7 -translate-x-1/2 animate-pop fill-[#f5c542] text-[#b8860b]" />}
        <div className={`rounded-full p-1 ${row.is_me ? "ring-2 ring-accent" : ""}`} style={{ background: MEDAL[index] }}>
          <Avatar url={row.photo_url} name={row.username} size={first ? 80 : 64} />
        </div>
        <span aria-hidden className="absolute -bottom-2 left-1/2 grid size-7 -translate-x-1/2 place-items-center rounded-full text-sm font-bold text-[#111] ring-2 ring-surface" style={{ background: MEDAL[index] }}>
          {row.rank}
        </span>
      </div>
      <p className="mt-2 w-full truncate text-sm font-semibold">{row.is_me ? "You" : row.username}</p>
      <LevelBadge level={row.level} size="sm" />
      <p className="font-serif text-xl leading-none">{fmt(row.points)}</p>
      <div aria-hidden className={`mt-1 w-full rounded-t-2xl ${HEIGHT[index]}`} style={{ background: `linear-gradient(180deg, ${MEDAL[index]}cc, ${MEDAL[index]}33)` }} />
    </Link>
  );
}

/** The top three: first in the middle and tallest, with a crown. Works with one or two people too. */
export function Podium({ rows }: { rows: LeaderRow[] }) {
  const top = rows.slice(0, 3);
  const order = [1, 0, 2].filter((i) => top[i]); // second, first, third
  return (
    <div className="flex items-end gap-2 rounded-[32px] bg-surface px-3 pt-10 shadow-soft ring-1 ring-border/60">
      {order.map((i) => (
        <Place key={top[i].username} row={top[i]} index={i} />
      ))}
    </div>
  );
}
