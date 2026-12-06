import { useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { haptic } from "../lib/haptics";

const TRIGGER = 72; // px of pull that counts as "refresh"

/** Pull down at the top of any screen to refetch what is on it. Touch only; a no-op on desktop. */
export function PullToRefresh() {
  const qc = useQueryClient();
  const [pull, setPull] = useState(0);
  const [busy, setBusy] = useState(false);
  const start = useRef<number | null>(null);
  const pulled = useRef(0);

  useEffect(() => {
    const down = (e: TouchEvent) => {
      const el = e.target as HTMLElement | null;
      const blocked = window.scrollY > 0 || document.querySelector("[aria-modal='true']") || el?.closest("input,textarea,select,[data-no-ptr]");
      start.current = blocked ? null : e.touches[0].clientY;
    };
    const move = (e: TouchEvent) => {
      if (start.current === null) return;
      const dy = e.touches[0].clientY - start.current;
      if (dy <= 0 || window.scrollY > 0) {
        pulled.current = 0;
        return setPull(0);
      }
      pulled.current = Math.min(dy * 0.5, 110);
      setPull(pulled.current);
    };
    const up = () => {
      const go = pulled.current >= TRIGGER / 2;
      start.current = null;
      pulled.current = 0;
      setPull(0);
      if (!go) return;
      haptic(10);
      setBusy(true);
      void qc.refetchQueries({ type: "active" }).finally(() => setBusy(false));
    };
    window.addEventListener("touchstart", down, { passive: true });
    window.addEventListener("touchmove", move, { passive: true });
    window.addEventListener("touchend", up);
    window.addEventListener("touchcancel", up);
    return () => {
      window.removeEventListener("touchstart", down);
      window.removeEventListener("touchmove", move);
      window.removeEventListener("touchend", up);
      window.removeEventListener("touchcancel", up);
    };
  }, [qc]);

  const y = busy ? 24 : pull;
  if (y <= 2) return null;
  return (
    <div aria-hidden className="pointer-events-none fixed inset-x-0 top-0 z-40 flex justify-center pt-[env(safe-area-inset-top)]" style={{ transform: `translateY(${y}px)` }}>
      <span className="grid size-9 place-items-center rounded-full bg-surface shadow-lift ring-1 ring-border/60">
        {busy ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" style={{ transform: `rotate(${pull * 3}deg)`, opacity: Math.min(1, pull / 36) }} />}
      </span>
    </div>
  );
}
