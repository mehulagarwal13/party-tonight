import { Link } from "react-router-dom";
import type { Offer } from "../format";
import { useActiveOffers, useOfferLeft } from "../useOffers";
import { OfferFace } from "./OfferFace";

function Slide({ o, index, receivedAt }: { o: Offer; index: number; receivedAt: number }) {
  const left = useOfferLeft(o, receivedAt);
  if (left === 0) return null; // ended while the page was open
  return (
    <Link
      to={`/offers/${o.id}`}
      aria-label={`${o.headline}. ${o.title}`}
      className="block w-[78%] max-w-[340px] shrink-0 snap-start transition active:scale-[0.97] sm:w-[320px]"
    >
      <OfferFace o={o} index={index} left={left} />
    </Link>
  );
}

/** A swipeable row of the offers running now. Nothing shows when there are none. Tap goes to the parties it covers. */
export function OfferStrip({ className = "" }: { className?: string }) {
  const { offers, receivedAt } = useActiveOffers();
  if (offers.length === 0) return null;
  return (
    <section aria-label="Offers" className={className}>
      <div className="no-scrollbar -mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-pl-4 px-4 pb-1 md:-mx-6 md:px-6">
        {offers.map((o, i) => <Slide key={o.id} o={o} index={i} receivedAt={receivedAt} />)}
      </div>
    </section>
  );
}
