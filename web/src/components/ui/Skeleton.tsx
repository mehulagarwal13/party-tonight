export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={`animate-shimmer rounded-2xl bg-[length:200%_100%] bg-gradient-to-r from-border/70 via-border/30 to-border/70 ${className}`}
    />
  );
}
