import { Zap } from "lucide-react";
import { endsIn, PALETTES, terms, type Offer } from "../format";

function Headline({ o, pop }: { o: Offer; pop: string }) {
  const capped = o.kind === "percent" && o.max_discount_paise;
  const [big, rest = ""] = o.headline.split(" OFF");
  return (
    <p className={`font-serif leading-none ${pop}`}>
      <span className="text-[44px] font-semibold tracking-tight">{big}</span>
      <span className="ml-1.5 text-xl font-semibold">OFF</span>
      {capped && <span className="mt-1 block font-sans text-sm font-semibold opacity-90">{rest.trim()}</span>}
    </p>
  );
}

/** The bold card itself: used by the swipeable strip and by the admin's live preview. */
export function OfferFace({ o, index, left }: { o: Offer; index: number; left: number | null }) {
  const p = PALETTES[index % PALETTES.length];
  return (
    <div className={`relative flex min-h-[158px] flex-col justify-between overflow-hidden rounded-3xl p-4 shadow-soft ${p.bg} ${p.fg}`}>
      <Zap aria-hidden className="absolute -right-3 -top-3 size-24 rotate-12 fill-current opacity-10" />
      <div className="flex items-start justify-between gap-2">
        <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider ${p.pill}`}>
          {o.flash && <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-current" />}
          {o.badge_text || (o.flash ? "Flash deal" : "Offer")}
        </span>
        {left != null && (
          <span role="timer" aria-live="off" className="rounded-full bg-black/25 px-2.5 py-1 text-xs font-semibold tabular-nums text-white backdrop-blur">
            Ends in {endsIn(left)}
          </span>
        )}
      </div>
      <div className="space-y-1">
        <Headline o={o} pop={p.pop} />
        <p className="line-clamp-1 text-sm font-semibold">{o.title}</p>
        <p className="line-clamp-1 text-xs opacity-85">{o.subtitle || terms(o) || "Applied automatically at checkout"}</p>
      </div>
    </div>
  );
}
