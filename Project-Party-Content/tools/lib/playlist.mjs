// The beats of a day as played: the hook and body from the content file, then the closing call-to-action card.
export const CTA_SECONDS = 4;
export function playlist(d) {
  const end = { d: CTA_SECONDS, cap: d.cta.on, scene: { k: "cta", day: d.n, text: d.cta.card, button: d.cta.button, note: d.cta.note }, dark: false };
  return [...d.beats, end];
}
