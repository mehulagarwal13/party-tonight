import type { components } from "../../types/api";
import { formatPrice } from "../../lib/money";

export type Offer = components["schemas"]["OfferCard"];
export type PartyOffer = components["schemas"]["PartyOffer"];
export type TierOffer = components["schemas"]["TierOffer"];
export type AdminOffer = components["schemas"]["AdminOffer"];

/** The platform's own ceiling per booking (api services/offers.CEILING_PAISE). Display estimates only. */
const CEILING = 200_000;

/** The least a feed card needs to be matched against an offer. */
export type Matchable = { id: string; area_label: string | null; host: { username: string } };

export function matchesParty(o: Offer, p: Matchable): boolean {
  if (o.scope === "parties") return o.party_ids.includes(p.id);
  if (o.scope === "hosts") return o.host_usernames.includes(p.host.username);
  if (o.scope === "area") return Boolean(o.area) && (p.area_label ?? "").toLowerCase().includes((o.area ?? "").toLowerCase());
  return true;
}

/** The loud line on a card, built the way the server builds it. */
export function headlineOf(kind: Offer["kind"], value: number, cap: number | null): string {
  if (kind === "flat") return `${formatPrice(value)} OFF`;
  return `${value}% OFF${cap ? ` up to ${formatPrice(cap)}` : ""}`;
}

/** What the offer would take off a booking of `listPaise`: the same rule the server applies, so the
 * badge and the checkout agree. The server decides at booking time; this is only for showing. */
export function estimate(o: Pick<Offer, "kind" | "value" | "max_discount_paise" | "min_ticket_paise">, listPaise: number): number {
  if (listPaise <= 0 || listPaise < o.min_ticket_paise) return 0;
  const off = o.kind === "percent" ? Math.floor((listPaise * o.value + 50) / 100) : o.value;
  return Math.max(0, Math.min(off, o.max_discount_paise ?? CEILING, CEILING, listPaise));
}

/** The offer that saves most on a card's cheapest ticket (offers arrive most important first). */
export function bestFor(offers: Offer[], p: Matchable & { price_from_paise: number }): { offer: Offer; saves: number } | null {
  let best: { offer: Offer; saves: number } | null = null;
  for (const offer of offers) {
    if (!matchesParty(offer, p)) continue;
    const saves = estimate(offer, p.price_from_paise);
    if (saves > 0 && (!best || saves > best.saves)) best = { offer, saves };
  }
  return best;
}

const two = (n: number) => String(n).padStart(2, "0");

/** "02:14:10", the way a flash-sale timer reads. */
export function hms(total: number): string {
  const s = Math.max(0, Math.floor(total));
  return `${two(Math.floor(s / 3600))}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}`;
}

/** A live clock for the last day, days and hours before that. */
export function endsIn(total: number): string {
  if (total >= 86_400) {
    const d = Math.floor(total / 86_400);
    const h = Math.floor((total % 86_400) / 3600);
    return `${d}d ${h}h`;
  }
  return hms(total);
}

/** The small print under a headline: what has to be true for the offer to apply. */
export function terms(o: Offer): string {
  return [o.min_ticket_paise > 0 ? `Min. booking ${formatPrice(o.min_ticket_paise)}` : null, o.first_booking_only ? "First booking only" : null]
    .filter(Boolean)
    .join(" · ");
}

/** Bold, Zepto-style cards: one palette per offer, chosen by its place in the list. */
export const PALETTES = [
  { bg: "bg-[linear-gradient(135deg,#111111_0%,#2b1d4a_100%)]", fg: "text-white", pop: "text-[#ffe14d]", pill: "bg-[#ffe14d] text-black" },
  { bg: "bg-[linear-gradient(135deg,#ff3d77_0%,#ff8a3d_100%)]", fg: "text-white", pop: "text-white", pill: "bg-white text-[#c4123f]" },
  { bg: "bg-[linear-gradient(135deg,#a78bfa_0%,#f0abfc_100%)]", fg: "text-black", pop: "text-black", pill: "bg-black text-white" },
  { bg: "bg-[linear-gradient(135deg,#0f8a4f_0%,#b6f26b_100%)]", fg: "text-black", pop: "text-black", pill: "bg-black text-[#b6f26b]" },
] as const;
