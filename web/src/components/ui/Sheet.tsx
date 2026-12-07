import { X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { useT } from "../../i18n";
import { useModalFocus } from "./useModalFocus";

/** A bottom sheet on phones (slides up, safe-area aware), a centred card on wide screens. Escape and the backdrop close it. */
export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const t = useT();
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  useEffect(() => {
    closeRef.current = onClose;
  });
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const key = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", key);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  useModalFocus(panel, open); // only when it opens: re-focusing on every render would pull focus out of its inputs
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center md:items-center">
      <div aria-hidden onClick={onClose} className="absolute inset-0 animate-backdrop bg-black/50 backdrop-blur-[2px]" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        tabIndex={-1}
        className="relative max-h-[88dvh] w-full max-w-lg animate-sheet overflow-y-auto rounded-t-[28px] bg-surface p-5 pb-safe shadow-lift outline-none md:rounded-[28px]"
      >
        <div aria-hidden className="mx-auto mb-3 h-1.5 w-10 rounded-full bg-border-strong/40 md:hidden" />
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 id={id} className="font-serif text-2xl">{title}</h2>
          <button type="button" onClick={onClose} aria-label={t("common.close")} className="press grid size-11 place-items-center rounded-full bg-border/50"><X aria-hidden className="size-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}
