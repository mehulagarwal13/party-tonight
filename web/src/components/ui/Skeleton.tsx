/** A shimmering placeholder. Give it the size of the thing it stands in for, so nothing jumps when the data arrives. */
export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={`animate-shimmer rounded-2xl bg-[length:200%_100%] bg-gradient-to-r from-border/70 via-border/25 to-border/70 ${className}`}
    />
  );
}
