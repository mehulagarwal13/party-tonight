import { ChevronUp } from "lucide-react";
import { Link } from "react-router-dom";
import { fmt, type Leaderboard, type Level } from "../types";
import { LevelBadge } from "./LevelBadge";

/** Sticks above the bottom bar so a thumb can reach it: where I stand right now. Tap it for my points. */
export function YouBar({ signedIn, board, level, hidden, onOpen }: { signedIn: boolean; board: Leaderboard | undefined; level: Level | undefined; hidden: boolean; onOpen: () => void }) {
  const base = "pointer-events-auto flex min-h-14 w-full items-center justify-between gap-3 rounded-full bg-primary px-5 text-on-primary shadow-lift";
  let inner;
  if (!signedIn) {
    return (
      <Link to="/login?next=/leaderboard" className={`press ${base}`}>
        <span className="font-medium">sign in to see where you stand</span>
        <ChevronUp aria-hidden className="size-5 rotate-90" />
      </Link>
    );
  }
  const me = board?.me;
  if (!me) inner = <span className="font-medium">not on this board</span>;
  else if (me.rank === null) inner = <span className="truncate text-sm font-medium">no points here yet. go to a party!</span>;
  else
    inner = (
      <>
        <span className="whitespace-nowrap font-serif text-xl">{hidden ? `you'd be #${fmt(me.rank)}` : `you are #${fmt(me.rank)}`}</span>
        <span className="whitespace-nowrap text-sm opacity-80">{fmt(me.points)} pts</span>
      </>
    );
  return (
    <button type="button" onClick={onOpen} aria-label="Open my points" className={`press ${base}`}>
      <span className="flex min-w-0 items-baseline gap-2">{inner}</span>
      <span className="flex items-center gap-2">
        {level && <LevelBadge level={level} size="sm" />}
        <ChevronUp aria-hidden className="size-5" />
      </span>
    </button>
  );
}
