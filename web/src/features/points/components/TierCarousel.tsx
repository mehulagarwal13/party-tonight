import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Level } from "../types";
import { TierCard } from "./TierCard";

const two = (n: number) => String(n).padStart(2, "0");

/** All the cards in a swipeable row that snaps to one at a time, with a 03 / 08 counter. Opens on your own card. */
export function TierCarousel({ tiers, lifetime }: { tiers: Level[]; lifetime: number }) {
  const row = useRef<HTMLUListElement>(null);
  const current = tiers.reduce((at, t, i) => (lifetime >= t.min_points ? i : at), 0);
  const [shown, setShown] = useState(current);
  const go = (i: number, smooth = true) => {
    const el = row.current?.children[Math.max(0, Math.min(tiers.length - 1, i))] as HTMLElement | undefined;
    el?.scrollIntoView({ behavior: smooth ? "smooth" : "instant", inline: "center", block: "nearest" });
  };
  useEffect(() => {
    go(current, false); // start on my card
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current]);
  const onScroll = () => {
    const el = row.current;
    if (!el) return;
    const mid = el.scrollLeft + el.clientWidth / 2;
    const kids = Array.from(el.children) as HTMLElement[];
    const nearest = kids.reduce((best, k, i) => (Math.abs(k.offsetLeft + k.offsetWidth / 2 - mid) < Math.abs(kids[best].offsetLeft + kids[best].offsetWidth / 2 - mid) ? i : best), 0);
    setShown(nearest);
  };
  return (
    <div className="space-y-3">
      <ul ref={row} onScroll={onScroll} aria-label="Your card collection, swipe sideways" className="pp-hide-scroll -mx-5 flex snap-x snap-mandatory gap-4 overflow-x-auto px-[14%] py-3">
        {tiers.map((t, i) => (
          <li key={t.key} className="w-[72%] max-w-64 shrink-0 snap-center">
            <TierCard tier={t} state={i === current ? "current" : i < current ? "owned" : "locked"} />
          </li>
        ))}
      </ul>
      <div className="flex items-center justify-center gap-4">
        <button type="button" aria-label="Previous card" onClick={() => go(shown - 1)} className="press grid size-11 place-items-center rounded-full bg-border/50"><ChevronLeft aria-hidden className="size-5" /></button>
        <p aria-live="polite" className="w-24 text-center font-serif text-xl tabular-nums">{two(shown + 1)} <span className="text-muted">/ {two(tiers.length)}</span></p>
        <button type="button" aria-label="Next card" onClick={() => go(shown + 1)} className="press grid size-11 place-items-center rounded-full bg-border/50"><ChevronRight aria-hidden className="size-5" /></button>
      </div>
    </div>
  );
}
