/** A tiny buzz on phones that support it (Android Chrome); silent everywhere else and for people who asked for less motion. */
export function haptic(pattern: number | number[] = 12): void {
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    navigator.vibrate?.(pattern);
  } catch {
    /* not supported: nothing to do */
  }
}
