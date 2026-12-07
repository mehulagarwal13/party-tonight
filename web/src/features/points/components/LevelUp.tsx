import { useEffect, useRef, useState } from "react";
import { useAuth } from "../../../app/auth";
import { Button } from "../../../components/ui/Button";
import { fireConfetti } from "../../../lib/confetti";
import type { MyPoints } from "../types";
import { TierCard } from "./TierCard";

const read = (key: string): string | null => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};
const write = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode: no celebration memory, no harm */
  }
};

/** Shows once, with confetti, when the person's tier is higher than the last one they saw on this device.
 *  The first ever look just remembers the tier. Mount it wherever points are loaded; only one ever shows. */
export function LevelUpCelebration({ data }: { data: MyPoints }) {
  const { user } = useAuth();
  const [closed, setClosed] = useState(false);
  const key = `pp-tier-${user?.id}`;
  const stored = user ? read(key) : null;
  const was = data.tiers.findIndex((t) => t.key === stored);
  const now = data.tiers.findIndex((t) => t.key === data.level.key);
  const up = !!user && was >= 0 && now > was && !closed;
  useEffect(() => {
    if (user && stored === null) write(key, data.level.key);
  }, [user, stored, key, data.level.key]);
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!up) return;
    fireConfetti();
    dialog.current?.focus();
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      write(key, data.level.key);
      setClosed(true);
    };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [up, key, data.level.key]);
  if (!up) return null;
  const close = () => {
    write(key, data.level.key);
    setClosed(true);
  };
  return (
    <div className="fixed inset-0 z-[60] grid place-items-center p-6">
      <div aria-hidden onClick={close} className="absolute inset-0 animate-backdrop bg-black/70" />
      <div ref={dialog} tabIndex={-1} role="dialog" aria-modal="true" aria-label="You reached a new tier" className="relative outline-none w-full max-w-xs animate-pop space-y-4 text-center text-white">
        <p className="font-serif text-4xl">level up!</p>
        <TierCard tier={data.level} state="current" />
        <p className="text-sm text-white/80">you are now a {data.level.name}. new card unlocked.</p>
        <Button full onClick={close}>keep going</Button>
      </div>
    </div>
  );
}
