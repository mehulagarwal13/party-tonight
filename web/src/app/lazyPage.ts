import { lazy, type ComponentType } from "react";

/**
 * A screen that is downloaded only when someone opens it, so the first visit to the home page does
 * not carry the admin, host, messaging and legal screens. `name` is the screen's named export.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function lazyPage<M extends Record<string, any>>(load: () => Promise<M>, name: keyof M) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  return lazy(() => load().then((m) => ({ default: m[name] as ComponentType<any> })));
}
