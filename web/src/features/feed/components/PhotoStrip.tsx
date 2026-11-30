import { ChevronLeft, ChevronRight } from "lucide-react";
import { useRef, useState } from "react";
import { useT } from "../../../i18n";

const API_URL = import.meta.env.VITE_API_URL ?? "";

/** The card's photos in a row you swipe sideways (snaps one photo at a time). Arrows appear on hover for mouse users. */
export function PhotoStrip({ photos }: { photos: string[] }) {
  const t = useT();
  const strip = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  if (photos.length === 0) return null;
  const many = photos.length > 1;
  const go = (e: React.MouseEvent, dir: -1 | 1) => {
    e.preventDefault(); // the whole card is a link: moving between photos must not open the party
    e.stopPropagation();
    const el = strip.current;
    if (el) el.scrollBy({ left: dir * el.clientWidth, behavior: "smooth" });
  };
  const arrow = "absolute top-1/2 z-10 hidden size-9 -translate-y-1/2 place-items-center rounded-full bg-black/45 text-white opacity-0 backdrop-blur transition group-hover:opacity-100 md:grid";
  return (
    <>
      <div
        ref={strip}
        tabIndex={0}
        role="group"
        aria-label={t("card.photos")}
        onScroll={(e) => setIndex(Math.round(e.currentTarget.scrollLeft / e.currentTarget.clientWidth))}
        className="absolute inset-0 flex snap-x snap-mandatory overflow-x-auto overscroll-x-contain [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {photos.map((src, i) => (
          <img key={src} src={`${API_URL}${src}`} alt="" draggable={false} loading={i === 0 ? "eager" : "lazy"} className="size-full shrink-0 snap-center object-cover" />
        ))}
      </div>
      {many && index > 0 && <button type="button" aria-label={t("card.prevPhoto")} onClick={(e) => go(e, -1)} className={`${arrow} left-2`}><ChevronLeft aria-hidden className="size-5" /></button>}
      {many && index < photos.length - 1 && <button type="button" aria-label={t("card.nextPhoto")} onClick={(e) => go(e, 1)} className={`${arrow} right-2`}><ChevronRight aria-hidden className="size-5" /></button>}
      {many && (
        <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-2 z-10 flex justify-center gap-1.5">
          {photos.map((_, i) => <span key={i} className={`h-1.5 rounded-full transition-all ${i === index ? "w-4 bg-white" : "w-1.5 bg-white/50"}`} />)}
        </div>
      )}
    </>
  );
}
