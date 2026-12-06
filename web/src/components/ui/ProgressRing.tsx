import type { ReactNode } from "react";

/** A circular progress meter (0 to 1) with room for a label in the middle. Decorative: put the numbers in text next to it. */
export function ProgressRing({ value, size = 56, stroke = 6, children, className = "" }: { value: number; size?: number; stroke?: number; children?: ReactNode; className?: string }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div aria-hidden className={`relative grid shrink-0 place-items-center ${className}`} style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} className="stroke-current opacity-20" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - Math.min(1, Math.max(0, value)))} className="stroke-current transition-[stroke-dashoffset] duration-1000 ease-out" />
      </svg>
      {children && <span className="absolute inset-0 grid place-items-center text-center">{children}</span>}
    </div>
  );
}
