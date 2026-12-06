import { useT } from "../../../i18n";
import { vibeLabel } from "../../../lib/vibes";

/** One swipeable row of vibes with emoji: tap to filter, tap again to clear. Drives the same `vibe` filter as the Vibe menu. */
export function VibeChips({ vibes, selected, onToggle, onAll }: { vibes: string[]; selected: string[]; onToggle: (v: string) => void; onAll: () => void }) {
  const t = useT();
  const chip = (on: boolean) => `press inline-flex min-h-11 shrink-0 items-center rounded-full border px-4 text-sm font-semibold capitalize ${on ? "border-primary bg-primary text-on-primary shadow-soft" : "border-border-strong/30 bg-surface text-text"}`;
  return (
    <div role="group" aria-label={t("feed.cats")} className="no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4 md:mx-0 md:px-0">
      <button type="button" aria-pressed={selected.length === 0} onClick={onAll} className={chip(selected.length === 0)}>{t("feed.catAll")}</button>
      {vibes.map((v) => (
        <button key={v} type="button" aria-pressed={selected.includes(v)} onClick={() => onToggle(v)} className={chip(selected.includes(v))}>{vibeLabel(v)}</button>
      ))}
    </div>
  );
}
