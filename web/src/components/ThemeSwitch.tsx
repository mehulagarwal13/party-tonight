import { Moon, Sun } from "lucide-react";
import { useState } from "react";
import { useT } from "../i18n";
import { applyTheme, getTheme, type Theme } from "../lib/theme";

const OPTIONS = [
  { value: "light", Icon: Sun, key: "theme.light" },
  { value: "dark", Icon: Moon, key: "theme.dark" },
] as const;

/** Two small buttons: light and dark. Until someone picks one, the page follows the device. */
export function ThemeSwitch({ className = "" }: { className?: string }) {
  const t = useT();
  const [theme, setTheme] = useState<Theme>(getTheme);
  // With no choice made yet the page follows the device, so show which of the two that is.
  const shown = theme === "system" ? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : theme;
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
          className={`grid size-8 place-items-center rounded-full transition ${shown === value ? "bg-primary text-on-primary shadow-soft" : "text-muted hover:text-text"}`}
        >
          <Icon aria-hidden className="size-4" />
        </button>
      ))}
    </div>
  );
}
