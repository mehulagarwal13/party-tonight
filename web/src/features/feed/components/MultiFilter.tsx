import { Check, ChevronDown, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { useT } from "../../../i18n";

export type Choice = { value: string; label: string };

/** One filter: a button that opens a list of tick boxes. Several choices can be on at once, and
 *  the little x on the button (or Clear in the list) clears just this filter. */
export function MultiFilter({ name, choices, selected, onToggle, onClear }: { name: string; choices: Choice[]; selected: string[]; onToggle: (value: string) => void; onClear: () => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  const on = selected.length > 0;

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  // Keep the list on the screen: slide it left when it would run off the right edge of a phone.
  useEffect(() => {
    if (!open || !panel.current) return;
    const r = panel.current.getBoundingClientRect();
    const over = r.right - (window.innerWidth - 12);
    setShift(over > 0 ? -over : 0);
  }, [open]);

  return (
    <div ref={root} className="relative">
      <div className={`flex h-10 items-center rounded-full border text-sm font-medium transition ${on ? "border-primary bg-primary text-on-primary shadow-soft" : "border-border-strong/40 bg-surface text-text"}`}>
        <button type="button" aria-haspopup="true" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className={`inline-flex h-full items-center gap-1.5 rounded-full pl-4 ${on ? "pr-2" : "pr-3"}`}>
          {name}{on && <span className="grid min-w-5 place-items-center rounded-full bg-on-primary/20 px-1 text-xs">{selected.length}</span>}
          <ChevronDown aria-hidden className={`size-4 transition ${open ? "rotate-180" : ""}`} />
        </button>
        {on && <button type="button" aria-label={t("filter.clearOne", { name })} onClick={() => { onClear(); setOpen(false); }} className="mr-1 grid size-8 place-items-center rounded-full hover:bg-on-primary/15"><X aria-hidden className="size-4" /></button>}
      </div>
      {open && (
        <div ref={panel} id={id} role="group" aria-label={name} style={{ transform: `translateX(${shift}px)` }} className="absolute left-0 top-full z-40 mt-2 w-64 max-w-[calc(100vw-1.5rem)] rounded-2xl border border-border bg-surface p-2 shadow-lift">
          <ul className="max-h-72 overflow-y-auto">
            {choices.map((c) => {
              const checked = selected.includes(c.value);
              return (
                <li key={c.value}>
                  <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl px-3 hover:bg-border/40">
                    <input type="checkbox" checked={checked} onChange={() => onToggle(c.value)} className="peer sr-only" />
                    <span aria-hidden className={`grid size-5 shrink-0 place-items-center rounded-md border transition peer-focus-visible:ring-2 peer-focus-visible:ring-primary ${checked ? "border-primary bg-primary text-on-primary" : "border-border-strong/60"}`}>{checked && <Check className="size-3.5" />}</span>
                    <span className="text-sm">{c.label}</span>
                  </label>
                </li>
              );
            })}
          </ul>
          <div className="mt-1 flex items-center justify-between border-t border-border px-2 pt-2">
            <button type="button" disabled={!on} onClick={() => { onClear(); }} className="min-h-10 px-2 text-sm underline disabled:no-underline disabled:opacity-40">{t("filter.clear")}</button>
            <button type="button" onClick={() => setOpen(false)} className="min-h-10 rounded-full bg-primary px-4 text-sm font-medium text-on-primary">{t("filter.done")}</button>
          </div>
        </div>
      )}
    </div>
  );
}
