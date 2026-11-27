/** "Only 3 seats left" / "Sold out" / "12 of 20 seats left", plus a tone for the colour. */
export function seatsInfo(left: number, capacity: number): { text: string; tone: "ok" | "few" | "none"; filled: number } {
  const filled = capacity > 0 ? Math.min(100, Math.round(((capacity - left) / capacity) * 100)) : 100;
  if (left <= 0) return { text: "Sold out", tone: "none", filled: 100 };
  if (left <= 5 || left / capacity <= 0.2) return { text: `Only ${left} seat${left === 1 ? "" : "s"} left`, tone: "few", filled };
  return { text: `${left} seats left`, tone: "ok", filled };
}

export const WHEN_TABS = [
  ["", "All"],
  ["tonight", "Tonight"],
  ["weekend", "This weekend"],
  ["next_week", "Next week"],
] as const;

export const PRICE_CHIPS = [
  ["0", "Free"],
  ["50000", "Under ₹500"],
  ["100000", "Under ₹1,000"],
] as const;

export const SIZE_CHIPS = [
  ["small", "Small (≤15)"],
  ["medium", "Medium (16–30)"],
  ["large", "Large (31+)"],
] as const;

export const ALCOHOL_CHIPS = [
  ["none", "No alcohol"],
  ["byob", "BYOB"],
  ["licensed_venue", "Licensed venue"],
] as const;

export const FILTER_KEYS = ["when", "area", "vibe", "max_price", "size", "alcohol"] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];

/** The feed's filters live in the URL, so they survive reloads and can be shared. */
export function feedQuery(params: URLSearchParams, cursor?: string): string {
  const q = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const value = params.get(key)?.trim();
    if (value) q.set(key, value);
  }
  if (cursor) q.set("cursor", cursor);
  q.set("limit", "12");
  return q.toString();
}

/** Toggle a filter: choosing the active value again clears it. */
export function toggleParam(params: URLSearchParams, key: FilterKey, value: string): URLSearchParams {
  const next = new URLSearchParams(params);
  if (!value || next.get(key) === value) next.delete(key);
  else next.set(key, value);
  return next;
}

type BookInfo = { label: string; enabled: boolean; kind: "book" | "request" | "waitlist" | "none" };

/** What the sticky action button says and does. Sold out turns into joining the waitlist. */
export function bookState(p: { status: string; sold_out: boolean; booking_mode?: string; tiers: { on_sale: boolean; seats_left: number }[] }): BookInfo {
  if (p.status === "cancelled") return { label: "Cancelled", enabled: false, kind: "none" };
  if (p.status !== "live") return { label: "Event has ended", enabled: false, kind: "none" };
  if (p.sold_out) return { label: "Join the waitlist", enabled: true, kind: "waitlist" };
  if (!p.tiers.some((t) => t.on_sale && t.seats_left > 0)) return { label: "Sales ended", enabled: false, kind: "none" };
  return p.booking_mode === "request" ? { label: "Ask to join", enabled: true, kind: "request" } : { label: "Book", enabled: true, kind: "book" };
}

export const POLICY_TEXT: Record<string, { name: string; lines: string[] }> = {
  flexible: { name: "Flexible", lines: ["Full ticket refund up to 24 hours before", "50% refund within 24 hours"] },
  moderate: { name: "Moderate", lines: ["Full ticket refund up to 72 hours before", "50% refund 24–72 hours before", "No refund within 24 hours"] },
  strict: { name: "Strict", lines: ["50% ticket refund up to 72 hours before", "No refund after that"] },
};

export const ALCOHOL_TEXT: Record<string, string> = {
  none: "No alcohol",
  byob: "BYOB (bring your own)",
  licensed_venue: "Licensed venue",
  served: "Alcohol served",
};
