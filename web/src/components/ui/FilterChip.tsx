import type { ReactNode } from "react";
import { haptic } from "../../lib/haptics";

// A toggle pill: outlined when off, filled when on. 44 px tall so a thumb never misses.
export function FilterChip({ label, active, onClick, icon }: { label: string; active: boolean; onClick: () => void; icon?: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => {
        haptic(6);
        onClick();
      }}
      className={`press inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border px-4 text-sm font-medium ${active ? "border-accent bg-accent text-on-accent shadow-soft" : "border-border-strong/40 bg-surface text-text hover:border-border-strong"}`}
    >
      {icon && <span aria-hidden className="inline-flex">{icon}</span>}
      {label}
    </button>
  );
}
