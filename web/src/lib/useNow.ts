import { useEffect, useState } from "react";

/** The current time, refreshed on an interval (a minute is plenty for "starts in 3h"). */
export function useNow(ms = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

/** "45m", "3h 10m", "2d 4h" until a time; null once it has started. */
export function untilText(iso: string | null | undefined, now: number): string | null {
  if (!iso) return null;
  const mins = Math.floor((new Date(iso).getTime() - now) / 60_000);
  if (mins < 0) return null;
  if (mins < 60) return `${Math.max(mins, 1)}m`;
  const h = Math.floor(mins / 60);
  if (h < 24) return `${h}h ${mins % 60}m`;
  return `${Math.floor(h / 24)}d ${h % 24}h`;
}
