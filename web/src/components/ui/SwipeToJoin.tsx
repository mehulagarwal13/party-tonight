import { ChevronsRight } from "lucide-react";
import { useRef, useState } from "react";
import { haptic } from "../../lib/haptics";

const THUMB = 48;

/**
 * Drag the thumb to the end to confirm. A plain tap or the Enter/Space key does the same thing, so it works
 * for keyboards, screen readers and shaky thumbs. With reduced motion the thumb does not spring back.
 */
export function SwipeToJoin({ label, onDone, className = "" }: { label: string; onDone: () => void; className?: string }) {
  const track = useRef<HTMLDivElement>(null);
  const start = useRef<{ x: number; moved: boolean } | null>(null);
  const [x, setX] = useState(0);
  const [drag, setDrag] = useState(false);
  const max = () => (track.current?.clientWidth ?? 200) - THUMB - 8;
  const done = () => {
    haptic([10, 30, 10]);
    onDone();
  };
  const reset = () => setX(0);
  return (
    <div ref={track} className={`relative h-14 select-none overflow-hidden rounded-full bg-accent text-on-accent shadow-soft ${className}`}>
      <span aria-hidden className="pointer-events-none absolute inset-0 grid place-items-center pl-10 text-[15px] font-semibold" style={{ opacity: 1 - Math.min(1, x / (max() * 0.7)) }}>{label}</span>
      <button
        type="button"
        aria-label={label}
        onClick={() => {
          if (!start.current?.moved) done(); // a tap, not a drag
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          start.current = { x: e.clientX - x, moved: false };
          setDrag(true);
        }}
        onPointerMove={(e) => {
          const s = start.current;
          if (!s) return;
          const nx = Math.min(max(), Math.max(0, e.clientX - s.x));
          if (Math.abs(nx - x) > 4) s.moved = true;
          setX(nx);
        }}
        onPointerUp={() => {
          setDrag(false);
          if (start.current?.moved && x >= max() * 0.85) done();
          else reset();
          setTimeout(() => (start.current = null), 0);
        }}
        onPointerCancel={() => {
          setDrag(false);
          reset();
          start.current = null;
        }}
        style={{ transform: `translateX(${x}px)`, touchAction: "pan-y" }}
        className={`absolute left-1 top-1 grid size-12 place-items-center rounded-full bg-primary text-on-primary shadow-soft ${drag ? "" : "transition-transform duration-300 ease-out"}`}
      >
        <ChevronsRight aria-hidden className="size-5" />
      </button>
    </div>
  );
}
