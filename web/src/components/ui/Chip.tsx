import type { ReactNode } from "react";

const TONES = {
  quiet: "bg-border/60 text-text/80",
  accent: "bg-accent text-on-accent",
  dark: "bg-primary text-on-primary",
  success: "bg-success/15 text-success",
  warning: "bg-warning/15 text-warning",
  danger: "bg-danger/12 text-danger",
};

/** A small pill for tags and status. The default is quiet; colour is left to the photos and the accent. */
export function Chip({ children, tone = "quiet", icon }: { children: ReactNode; tone?: keyof typeof TONES; icon?: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-[13px] font-medium capitalize ${TONES[tone]}`}>
      {icon && <span aria-hidden className="inline-flex">{icon}</span>}
      {children}
    </span>
  );
}
