import { useQuery } from "@tanstack/react-query";
import { Zap } from "lucide-react";
import { api } from "../../../lib/api";
import { formatPrice } from "../../../lib/money";
import { endsIn, PALETTES, terms, type PartyOffer } from "../format";
import { useOfferLeft } from "../useOffers";

/** What offer this viewer gets on a party, and the price after it. Shared by the banner and the ticket rows. */
export function usePartyOffer(partyId: string) {
  const q = useQuery({ queryKey: ["offers", "party", partyId], queryFn: () => api<PartyOffer>(`/offers/for-party/${partyId}`), staleTime: 30_000, retry: false });
  return { data: q.data, receivedAt: q.dataUpdatedAt };
}

/** The loud strip above the tickets: the offer, what it does to the price, and the time left. */
export function OfferBanner({ partyId }: { partyId: string }) {
  const { data, receivedAt } = usePartyOffer(partyId);
  const offer = data?.offer;
  const left = useOfferLeft(offer ?? undefined, receivedAt);
  if (!data || !offer || left === 0) return null;
  const p = PALETTES[0];
  return (
    <section aria-label="Offer" className={`relative overflow-hidden rounded-3xl p-4 shadow-soft ${p.bg} ${p.fg}`}>
      <Zap aria-hidden className="absolute -right-3 -top-3 size-24 rotate-12 fill-current opacity-10" />
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1">
          <p className={`font-serif text-3xl font-semibold leading-none ${p.pop}`}>{offer.headline}</p>
          <p className="text-sm font-semibold">{offer.title}</p>
          <p className="text-xs opacity-85">Applied automatically at checkout{terms(offer) ? ` · ${terms(offer)}` : ""}</p>
        </div>
        {left != null && (
          <span role="timer" aria-live="off" className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-bold tabular-nums ${p.pill}`}>
            {endsIn(left)}
          </span>
        )}
      </div>
      {data.price_paise != null && data.price_after_paise != null && (
        <p className="mt-3 flex items-baseline gap-2 border-t border-white/20 pt-3">
          <span className="text-sm opacity-80">From</span>
          <span className="font-serif text-2xl font-semibold">{formatPrice(data.price_after_paise)}</span>
          <s className="text-sm opacity-70">{formatPrice(data.price_paise)}</s>
        </p>
      )}
    </section>
  );
}

/** A ticket's price: struck through with the offer price beside it when an offer covers it. */
export function TierPrice({ partyId, tierId, price }: { partyId: string; tierId: string; price: number }) {
  const { data } = usePartyOffer(partyId);
  const hit = data?.tiers.find((t) => t.tier_id === tierId);
  if (!hit) return <p className="font-serif text-xl">{formatPrice(price)}</p>;
  return (
    <p className="text-right leading-tight">
      <span className="font-serif text-xl text-success">{formatPrice(hit.price_after_paise)}</span>
      <s className="block text-xs text-muted">{formatPrice(price)}</s>
    </p>
  );
}
