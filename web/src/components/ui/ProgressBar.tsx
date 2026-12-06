/** A thin accessible bar: how full something is (seats sold, checklist steps). */
export function ProgressBar({ value, max, label, tone = "accent", className = "" }: { value: number; max: number; label: string; tone?: "accent" | "success" | "warning"; className?: string }) {
  const pct = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  const fill = tone === "success" ? "bg-success" : tone === "warning" ? "bg-warning" : "bg-accent";
  return (
    <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={Math.min(value, max)} className={`h-2 overflow-hidden rounded-full bg-border ${className}`}>
      <div className={`h-full rounded-full transition-[width] duration-700 ${fill}`} style={{ width: `${pct}%` }} />
    </div>
  );
}
