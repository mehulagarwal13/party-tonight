import type { HTMLAttributes } from "react";

export function Card({ className = "", ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-3xl border border-border/70 bg-surface p-5 shadow-soft ${className}`} {...rest} />;
}
