/** A little emoji in front of each vibe, so the chips read at a glance. Unknown vibes just show their name. */
const EMOJI: Record<string, string> = {
  chill: "😌", bollywood: "🎬", techno: "🎧", games: "🎲", karaoke: "🎤", "live-music": "🎸",
  dance: "💃", dinner: "🍽️", rooftop: "🌆", indie: "🎶", "lo-fi": "☕", throwback: "📼",
};

export function vibeLabel(vibe: string): string {
  return EMOJI[vibe] ? `${EMOJI[vibe]} ${vibe}` : vibe;
}
