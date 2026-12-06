import { Lock } from "lucide-react";
import "../points.css";
import { art, isFoil, RARITY_COLOR } from "../tierArt";
import { fmt, type Level } from "../types";

/** A collectible card for one tier. Owned cards are in colour (rare and up have a foil sheen), the one
 *  you are on wears a ring, and tiers still ahead are silhouettes that say when they unlock. */
export function TierCard({ tier, state, className = "" }: { tier: Level; state: "owned" | "current" | "locked"; className?: string }) {
  const a = art(tier.key);
  const locked = state === "locked";
  const color = RARITY_COLOR[tier.rarity] ?? RARITY_COLOR.common;
  return (
    <div
      role="group"
      aria-label={locked ? `locked card, unlocks at ${fmt(tier.min_points)} points` : `${tier.name}, ${tier.rarity} card${state === "current" ? ", your card" : ""}`}
      className={`relative flex aspect-[3/4] w-full select-none flex-col overflow-hidden rounded-[28px] p-4 shadow-lift ${!locked && isFoil(tier.rarity) ? "pp-holo" : ""} ${state === "current" ? "ring-4 ring-accent" : "ring-1 ring-black/10"} ${className}`}
      style={locked ? { background: "linear-gradient(160deg, #2a2825, #14130f)", color: "#8c8579" } : { background: `linear-gradient(160deg, ${a.from}, ${a.to})`, color: a.ink }}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider text-white" style={{ background: locked ? "#4a463e" : color }}>
          {locked ? "???" : tier.rarity}
        </span>
        {state === "current" && <span className="whitespace-nowrap rounded-full bg-black/80 px-2.5 py-1 text-[11px] font-semibold text-white">you are here</span>}
      </div>
      <div aria-hidden className="grid flex-1 place-items-center text-[88px] leading-none" style={locked ? { filter: "brightness(0) opacity(0.45)" } : { filter: "drop-shadow(0 6px 10px rgba(0,0,0,.25))" }}>
        {a.emoji}
      </div>
      <div className="space-y-0.5 text-center">
        {locked ? (
          <>
            <p className="font-serif text-xl">a card you have not found yet</p>
            <p className="inline-flex items-center justify-center gap-1 text-sm"><Lock aria-hidden className="size-3.5" />unlocks at {fmt(tier.min_points)} points</p>
          </>
        ) : (
          <>
            <p className="font-serif text-2xl leading-tight">{tier.name}</p>
            <p className="text-sm opacity-75">{tier.min_points === 0 ? "where everyone starts" : `${fmt(tier.min_points)}+ points`}</p>
          </>
        )}
      </div>
    </div>
  );
}
