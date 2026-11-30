import { BadgeCheck } from "lucide-react";

/** A small tick shown next to people whose identity our team has checked. */
export function VerifiedBadge({ size = 16, label = "Verified" }: { size?: number; label?: string }) {
  return (
    <span title={label} className="inline-flex shrink-0 items-center text-primary">
      <BadgeCheck aria-label={label} role="img" width={size} height={size} strokeWidth={2.2} />
    </span>
  );
}
