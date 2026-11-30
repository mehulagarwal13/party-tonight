import { Monitor, Moon, Sun } from "lucide-react";
import { useState } from "react";
import { useT } from "../i18n";
import { applyTheme, getTheme, type Theme } from "../lib/theme";

const OPTIONS = [
  { value: "system", Icon: Monitor, key: "theme.system" },
  { value: "light", Icon: Sun, key: "theme.light" },
  { value: "dark", Icon: Moon, key: "theme.dark" },
] as const;

/** Three small buttons: follow the device, light, dark. */
export function ThemeSwitch({ className = "" }: { className?: string }) {
  const t = useT();
  const [theme, setTheme] = useState<Theme>(getTheme);
  return (
    <div role="group" aria-label={t("theme.label")} className={`inline-flex rounded-full bg-border/50 p-0.5 ${className}`}>
      {OPTIONS.map(({ value, Icon, key }) => (
        <button
          key={value}
          type="button"
          aria-pressed={theme === value}
          aria-label={t(key)}
          title={t(key)}
          onClick={() => {
            setTheme(value);
            applyTheme(value);
          }}
          className={`grid size-8 place-items-center rounded-full transition ${theme === value ? "bg-primary text-on-primary shadow-soft" : "text-muted hover:text-text"}`}
        >
          <Icon aria-hidden className="size-4" />
        </button>
      ))}
    </div>
  );
}
