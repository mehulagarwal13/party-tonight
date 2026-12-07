import { Crown } from "lucide-react";
import { useT } from "../../i18n";

/** Shown next to hosts who meet every Superhost target. `small` is the icon alone, for tight rows. */
export function SuperhostBadge({ small = false }: { small?: boolean }) {
  const t = useT();
  const label = t("superhost.badge");
  if (small) return <Crown role="img" aria-label={label} className="size-4 shrink-0 fill-sun text-amber-700" />;
  return (
    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-sun px-2.5 py-0.5 font-sans text-xs font-bold text-black">
      <Crown aria-hidden className="size-3.5" />{label}
    </span>
  );
}
