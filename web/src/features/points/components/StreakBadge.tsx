import { Flame } from "lucide-react";
import type { MyPoints } from "../types";

/** The going-out streak: a flame and the number of weeks in a row. Grey while there is none. */
export function StreakBadge({ streak }: { streak: MyPoints["streak"] }) {
  const on = streak.weeks > 0;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-[13px] font-semibold ${on ? "bg-[#ffe1c2] text-[#8a3b00]" : "bg-border/60 text-muted"}`}>
      <Flame aria-hidden className={`size-4 ${on ? "fill-[#ff8a1f] text-[#e35d00]" : ""}`} />
      {on ? `${streak.weeks} ${streak.weeks === 1 ? "week" : "weeks"} in a row` : "no streak yet"}
    </span>
  );
}
