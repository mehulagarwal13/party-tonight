import { Zap } from "lucide-react";
import { bestFor, type Matchable } from "../format";
import { useActiveOffers } from "../useOffers";

/** A small corner badge for a feed card when a running offer covers it. Reads the shared offers list. */
export function OfferBadge({ party, className = "" }: { party: Matchable & { price_from_paise: number }; className?: string }) {
  const { offers } = useActiveOffers();
  const hit = bestFor(offers, party);
  if (!hit) return null;
  const { offer } = hit;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full bg-[#ffe14d] px-2.5 py-1 text-[11px] font-extrabold uppercase tracking-wide text-black shadow-soft ${className}`}>
      <Zap aria-hidden className="size-3 fill-current" />
      {offer.headline.split(" up to")[0]}
    </span>
  );
}
