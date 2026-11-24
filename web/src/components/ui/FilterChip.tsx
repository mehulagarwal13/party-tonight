// A toggle pill: outlined when off, filled black/beige when on.
export function FilterChip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`h-10 shrink-0 rounded-full border px-4 text-sm ${active ? "border-primary bg-primary text-on-primary" : "border-border bg-surface text-text"}`}
    >
      {label}
    </button>
  );
}
