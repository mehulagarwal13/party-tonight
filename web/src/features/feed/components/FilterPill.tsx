import { ChevronDown } from "lucide-react";

/** A filter you can see is a menu: a pill with a small arrow. Filled once something is chosen, and it then shows the choice. */
export function FilterPill({ label, active, onClick, icon }: { label: string; active: boolean; onClick: () => void; icon?: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      onClick={onClick}
      className={`flex h-10 max-w-full shrink-0 items-center gap-1.5 rounded-full border pl-4 pr-3 text-sm font-medium transition duration-150 active:scale-95 ${active ? "border-accent bg-accent text-on-accent shadow-soft" : "border-border-strong/40 bg-surface text-text hover:border-border-strong"}`}
    >
      {icon}
      <span className="truncate">{label}</span>
      <ChevronDown aria-hidden className="size-4 shrink-0 opacity-70" />
    </button>
  );
}
