import { art } from "../tierArt";
import type { Level } from "../types";

/** A small coloured pill for a tier: its emoji and name. */
export function LevelBadge({ level, size = "md" }: { level: Pick<Level, "key" | "name">; size?: "sm" | "md" }) {
  const a = art(level.key);
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full font-semibold ${size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-3 py-1 text-[13px]"}`}
      style={{ background: `linear-gradient(135deg, ${a.from}, ${a.to})`, color: a.ink }}
    >
      <span aria-hidden>{a.emoji}</span>
      {level.name}
    </span>
  );
}
