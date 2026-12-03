import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { Button } from "../../../components/ui/Button";
import { FilterChip } from "../../../components/ui/FilterChip";
import { useT } from "../../../i18n";
import type { Key } from "../../../i18n/en";
import { haptic } from "../../../lib/haptics";
import { vibeLabel } from "../../../lib/vibes";
import { ALCOHOL_CHIPS, PRICE_CHIPS, SIZE_CHIPS, WHEN_TABS, type FilterKey } from "../format";

export type Section = "date" | "price" | "size" | "vibe" | "alcohol" | "distance";
const RADIUS = [2, 5, 10, 25];

const TITLE: Record<Section, Key> = {
  date: "home.label.when",
  price: "home.label.price",
  size: "home.label.size",
  vibe: "home.label.vibe",
  alcohol: "home.label.alcohol",
  distance: "home.label.distance",
};

/** The choices for ONE filter, opened from its pill: a sheet from the bottom on phones, a small card on bigger screens.
 * Picking an option applies it and closes the list; picking the chosen one again clears it. */
export function FilterMenu({
  section, onClose, params, set, setDay, setRadius, vibes, onNearOff,
}: {
  section: Section | null;
  onClose: () => void;
  params: URLSearchParams;
  set: (key: FilterKey, value: string) => void;
  setDay: (value: string) => void;
  setRadius: (km: number) => void;
  vibes: string[];
  onNearOff: () => void;
}) {
  const t = useT();
  const dialog = useRef<HTMLDialogElement>(null);
  const open = section !== null;
  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (open && !d.open) d.showModal(); // the browser traps focus and closes on Esc
    if (!open && d.open) d.close();
  }, [open]);

  const pick = (key: FilterKey, value: string) => {
    haptic(8);
    set(key, value);
    onClose();
  };
  const chip = (key: FilterKey, value: string, label: string) => (
    <FilterChip key={value} label={label} active={params.get(key) === value} onClick={() => pick(key, value)} />
  );

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()} // a tap on the dimmed area closes it
      aria-label={section ? t(TITLE[section]) : undefined}
      className="fixed inset-x-0 bottom-0 top-auto m-0 max-h-[80dvh] w-full max-w-none rounded-t-3xl bg-background p-0 text-text shadow-lift backdrop:bg-black/50 md:inset-0 md:m-auto md:h-fit md:max-w-md md:rounded-3xl"
    >
      {section && (
        <div className="flex max-h-[80dvh] flex-col">
          <div className="flex items-center justify-between px-5 pb-2 pt-4">
            <h2 className="font-serif text-2xl">{t(TITLE[section])}</h2>
            <button type="button" onClick={onClose} aria-label={t("home.close")} className="grid size-10 place-items-center rounded-full text-muted hover:bg-border/60 hover:text-text">
              <X aria-hidden className="size-5" />
            </button>
          </div>
          <div className="space-y-4 overflow-y-auto px-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
            {section === "date" && (
              <>
                <div className="flex flex-wrap gap-2">{WHEN_TABS.filter(([v]) => v).map(([v]) => chip("when", v, t(`home.when.${v}` as Key)))}</div>
                <label className="block space-y-2">
                  <span className="text-sm font-semibold">{t("home.label.day")}</span>
                  <input type="date" value={params.get("on") ?? ""} onChange={(e) => { setDay(e.target.value); if (e.target.value) onClose(); }} className="block h-11 w-full rounded-xl border border-border-strong/40 bg-surface px-3 text-base [color-scheme:inherit]" />
                </label>
              </>
            )}
            {section === "price" && <div className="flex flex-wrap gap-2">{PRICE_CHIPS.map(([v]) => chip("max_price", v, t(`home.price.${v}` as Key)))}</div>}
            {section === "size" && <div className="flex flex-wrap gap-2">{SIZE_CHIPS.map(([v]) => chip("size", v, t(`home.size.${v}` as Key)))}</div>}
            {section === "alcohol" && <div className="flex flex-wrap gap-2">{ALCOHOL_CHIPS.map(([v]) => chip("alcohol", v, t(`home.alcohol.${v}` as Key)))}</div>}
            {section === "vibe" && <div className="flex flex-wrap gap-2">{vibes.map((v) => chip("vibe", v, vibeLabel(v)))}</div>}
            {section === "distance" && (
              <>
                <div className="flex flex-wrap gap-2">
                  {RADIUS.map((km) => (
                    <FilterChip key={km} label={t("home.nearOn", { n: km })} active={(params.get("radius_km") ?? "10") === String(km)} onClick={() => { setRadius(km); onClose(); }} />
                  ))}
                </div>
                <Button variant="outline" full onClick={() => { onNearOff(); onClose(); }}>{t("home.nearOff")}</Button>
              </>
            )}
          </div>
        </div>
      )}
    </dialog>
  );
}
