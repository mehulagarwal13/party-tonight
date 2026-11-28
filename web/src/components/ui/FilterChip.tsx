// A toggle pill: outlined when off, filled black/beige when on.
export function FilterChip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`h-10 shrink-0 rounded-full border px-4 text-sm font-medium transition duration-150 active:scale-95 ${active ? "border-primary bg-primary text-on-primary shadow-soft" : "border-border-strong/40 bg-surface text-text hover:border-border-strong"}`}
    >
      {label}
    </button>
  );
}
