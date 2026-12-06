import type { HTMLAttributes } from "react";

/** A soft surface. `interactive` lifts on hover and squishes on press (use it when the whole card is a link). */
export function Card({ className = "", interactive, ...rest }: HTMLAttributes<HTMLDivElement> & { interactive?: boolean }) {
  return (
    <div
      className={`rounded-3xl border border-border/70 bg-surface p-5 shadow-soft ${interactive ? "press hover:-translate-y-0.5 hover:shadow-lift" : ""} ${className}`}
      {...rest}
    />
  );
}
