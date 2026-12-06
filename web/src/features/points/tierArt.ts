// How each tier looks. The names, thresholds and rarity come from the server (services/levels.py);
// only the art lives here. Colours are fixed pairs so a card looks the same in light and dark mode.
export type TierArt = { emoji: string; from: string; to: string; ink: string };

export const TIER_ART: Record<string, TierArt> = {
  wallflower: { emoji: "🌱", from: "#ece7db", to: "#cdc5b1", ink: "#3d392f" },
  plus_one: { emoji: "🎟️", from: "#f3e6cf", to: "#dcc08d", ink: "#4a3511" },
  butterfly: { emoji: "🦋", from: "#d3f2e1", to: "#86d3b0", ink: "#0d4a36" },
  regular: { emoji: "🪩", from: "#d3e5ff", to: "#85b2f0", ink: "#12366b" },
  insider: { emoji: "🕶️", from: "#ddd0ff", to: "#9a82ee", ink: "#2b1670" },
  main_character: { emoji: "✨", from: "#ffd3ee", to: "#d487f0", ink: "#531156" },
  headliner: { emoji: "🎤", from: "#ffcba5", to: "#ff7889", ink: "#561126" },
  legend: { emoji: "👑", from: "#ffe48f", to: "#f4994a", ink: "#3a1c00" },
};
export const FALLBACK_ART = TIER_ART.wallflower;

export const RARITY_COLOR: Record<string, string> = {
  common: "#6b645a",
  uncommon: "#1f8a5b",
  rare: "#2a6fdb",
  epic: "#8b3fd1",
  legendary: "#c27a00",
};
export const isFoil = (rarity: string): boolean => rarity === "rare" || rarity === "epic" || rarity === "legendary";
export const art = (key: string): TierArt => TIER_ART[key] ?? FALLBACK_ART;
