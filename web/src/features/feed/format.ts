import type { Key } from "../../i18n/en";
import type { T } from "../../i18n";

/** The photos a card swipes through: the feed's list, or just the cover for older data. */
export function cardPhotos(p: { photos?: string[]; cover_url: string | null }): string[] {
  if (p.photos && p.photos.length > 0) return p.photos;
  return p.cover_url ? [p.cover_url] : [];
}

/** "Only 3 seats left" / "Sold out" / "12 of 20 seats left", plus a tone for the colour. */
export function seatsInfo(left: number, capacity: number): { text: string; tone: "ok" | "few" | "none"; filled: number } {
  const filled = capacity > 0 ? Math.min(100, Math.round(((capacity - left) / capacity) * 100)) : 100;
  if (left <= 0) return { text: "Sold out", tone: "none", filled: 100 };
  if (left <= 5 || left / capacity <= 0.2) return { text: `Only ${left} seat${left === 1 ? "" : "s"} left`, tone: "few", filled };
  return { text: `${left} seats left`, tone: "ok", filled };
}

/** Each filter offers several choices at once: within a filter any of them matches. */
export const WHEN_OPTIONS = ["tonight", "weekend", "next_week"] as const;
export const PRICE_OPTIONS = ["free", "to_500", "500_to_1000", "over_1000"] as const;
export const SIZE_OPTIONS = ["small", "medium", "large"] as const;
export const ALCOHOL_OPTIONS = ["none", "byob", "licensed_venue"] as const;

/** Filters that take several values (kept in the link as `a,b,c`). */
export const MULTI_KEYS = ["when", "price", "size", "alcohol", "vibe"] as const;
export type MultiKey = (typeof MULTI_KEYS)[number];
const SINGLE_KEYS = ["area", "q", "on", "lat", "lng", "radius_km", "max_price"] as const;
export const FILTER_KEYS = [...MULTI_KEYS, ...SINGLE_KEYS] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];

/** The values chosen for one filter. */
export function selectedOf(params: URLSearchParams, key: MultiKey): string[] {
  return (params.get(key) ?? "").split(",").map((v) => v.trim()).filter(Boolean);
}

/** The feed's filters live in the URL, so they survive reloads and can be shared. A filter with
 *  several values is sent to the server as repeated parameters. */
export function feedQuery(params: URLSearchParams, cursor?: string): string {
  const q = new URLSearchParams();
  for (const key of MULTI_KEYS) for (const v of selectedOf(params, key)) q.append(key, v);
  for (const key of SINGLE_KEYS) {
    const value = params.get(key)?.trim();
    if (value) q.set(key, value);
  }
  if (cursor) q.set("cursor", cursor);
  q.set("limit", "12");
  return q.toString();
}

/** Tick or untick one choice of a filter; the others stay as they are. */
export function toggleMulti(params: URLSearchParams, key: MultiKey, value: string): URLSearchParams {
  const next = new URLSearchParams(params);
  const now = selectedOf(params, key);
  const after = now.includes(value) ? now.filter((v) => v !== value) : [...now, value];
  if (after.length) next.set(key, after.join(","));
  else next.delete(key);
  return next;
}

/** Clear one filter (or a few keys) and leave everything else alone. */
export function clearKeys(params: URLSearchParams, ...keys: FilterKey[]): URLSearchParams {
  const next = new URLSearchParams(params);
  for (const k of keys) next.delete(k);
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

/** The seats line in the reader's language. (`seatsInfo` keeps the English text for tests and tone.) */
export function seatsText(t: T, left: number, capacity: number): string {
  if (left <= 0) return t("seats.soldOut");
  if (left <= 5 || left / capacity <= 0.2) return left === 1 ? t("seats.one") : t("seats.few", { n: left });
  return t("seats.ok", { n: left });
}

const BOOK_KEYS: Record<string, Key> = {
  Book: "book.book",
  "Ask to join": "book.request",
  "Join the waitlist": "book.waitlist",
  Cancelled: "book.cancelled",
  "Event has ended": "book.ended",
  "Sales ended": "book.salesEnded",
};
/** The booking button's label, translated. */
export const bookLabel = (t: T, label: string): string => (BOOK_KEYS[label] ? t(BOOK_KEYS[label]) : label);

const POLICY_LINES: Record<string, number> = { flexible: 2, moderate: 3, strict: 2 };
/** A cancellation policy's name and lines, in the reader's language. */
export function policyText(t: T, policy: string): { name: string; lines: string[] } {
  const n = POLICY_LINES[policy] ?? 0;
  if (!n) return { name: policy, lines: [] };
  return {
    name: t(`policy.${policy}.name` as Key),
    lines: Array.from({ length: n }, (_, i) => t(`policy.${policy}.${i}` as Key)),
  };
}

/** "No alcohol", "BYOB"... in the reader's language. */
export const alcoholText = (t: T, policy: string): string => t(`alcohol.${policy}` as Key);
