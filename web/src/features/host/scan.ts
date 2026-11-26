import { ApiError } from "../../lib/api";

export type ScanTone = "success" | "warn" | "error";
export type ScanResult = { tone: ScanTone; title: string; detail: string };

const BY_CODE: Record<string, { tone: ScanTone; title: string }> = {
  already_checked_in: { tone: "warn", title: "Already checked in" },
  not_confirmed: { tone: "error", title: "No confirmed booking" },
  invalid_ticket: { tone: "error", title: "Not a ticket for this party" },
  too_early: { tone: "warn", title: "Too early" },
  ended: { tone: "error", title: "Party has ended" },
  party_not_live: { tone: "error", title: "Party is not running" },
};

/** What the host sees for a failed scan. The server's message already names the guest. */
export function resultFromError(e: unknown): ScanResult {
  if (e instanceof ApiError) {
    const known = BY_CODE[e.code];
    if (known) return { ...known, detail: e.message };
    return { tone: "error", title: "Could not check in", detail: e.message };
  }
  return { tone: "error", title: "No connection", detail: "Could not reach the server. Try again." };
}

/**
 * Cameras read the same code many times a second. This accepts a code once, then ignores it for
 * `ms` (so a guest is not scanned twice by accident), while a different code is accepted at once.
 */
export function createCooldown(ms: number, now: () => number = Date.now) {
  const seen = new Map<string, number>();
  return (code: string): boolean => {
    const t = now();
    const last = seen.get(code);
    if (last !== undefined && t - last < ms) return false;
    seen.set(code, t);
    return true;
  };
}
