import { Moon, Sun } from "lucide-react";
import { useState } from "react";
import { useT } from "../i18n";
import { applyTheme, getTheme, type Theme } from "../lib/theme";

const OPTIONS = [
  { value: "light", Icon: Sun, key: "theme.light" },
  { value: "dark", Icon: Moon, key: "theme.dark" },
] as const;

/** Two small buttons: light and dark. Until someone picks one, the page follows the device. */
export function ThemeSwitch({ className = "", compact }: { className?: string; compact?: boolean }) {
  const t = useT();
  const [theme, setTheme] = useState<Theme>(getTheme);
  // With no choice made yet the page follows the device, so show which of the two that is.
  const shown = theme === "system" ? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : theme;
  if (compact) {
    // One button on a phone: it flips between light and dark and shows the one you will get.
    const next = shown === "dark" ? "light" : "dark";
    const Next = next === "dark" ? Moon : Sun;
    return (
      <button type="button" aria-label={t(next === "dark" ? "theme.dark" : "theme.light")} onClick={() => { setTheme(next); applyTheme(next); }} className={`press grid size-11 place-items-center rounded-full text-muted hover:bg-border/60 hover:text-text ${className}`}>
        <Next aria-hidden className="size-5" />
      </button>
    );
  }
  return (
    <div role="group" aria-label={t("theme.label")} className={`inline-flex rounded-full bg-border/50 p-0.5 ${className}`}>
      {OPTIONS.map(({ value, Icon, key }) => (
        <button
          key={value}
          type="button"
          aria-pressed={shown === value}
          aria-label={t(key)}
          title={t(key)}
          onClick={() => {
            setTheme(value);
            applyTheme(value);
          }}
          className={`grid size-8 place-items-center rounded-full transition ${shown === value ? "bg-accent text-on-accent shadow-soft" : "text-muted hover:text-text"}`}
        >
          <Icon aria-hidden className="size-4" />
        </button>
      ))}
    </div>
  );
}
