import { useEffect, useState } from "react";

/**
 * Seconds left, counted down from the server's own number (so a wrong phone clock cannot change it).
 * `receivedAt` is when that number arrived (the query's dataUpdatedAt).
 */
export function useCountdown(secondsLeft: number | null | undefined, receivedAt: number): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (secondsLeft == null) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [secondsLeft, receivedAt]);
  // `now` can be a tick older than fresh server data; never count from before it arrived.
  return secondsLeft == null ? null : remaining(secondsLeft, receivedAt, Math.max(now, receivedAt));
}

export function remaining(secondsLeft: number, receivedAt: number, now: number): number {
  return Math.max(0, Math.round(secondsLeft - (now - receivedAt) / 1000));
}

export function clock(total: number): string {
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
