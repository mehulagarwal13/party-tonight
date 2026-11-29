import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { en, type Key } from "./en";
import { hi } from "./hi";

export type Lang = "en" | "hi";
const DICTIONARIES: Record<Lang, Record<Key, string>> = { en, hi };
const STORE = "pp.lang";

/** The saved choice, else the browser's language (Hindi speakers get Hindi), else English. */
export function pickLanguage(saved: string | null, browser: string | undefined): Lang {
  if (saved === "en" || saved === "hi") return saved;
  return browser?.toLowerCase().startsWith("hi") ? "hi" : "en";
}

/** Fill {name}-style blanks in a sentence. */
export function fill(text: string, vars?: Record<string, string | number>): string {
  return vars ? text.replace(/\{(\w+)\}/g, (_, k: string) => String(vars[k] ?? `{${k}}`)) : text;
}

export function translate(lang: Lang, key: Key, vars?: Record<string, string | number>): string {
  return fill(DICTIONARIES[lang][key] ?? en[key], vars);
}

export type T = (key: Key, vars?: Record<string, string | number>) => string;

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: T } | null>(null);

function readSaved(): string | null {
  try {
    return localStorage.getItem(STORE);
  } catch {
    return null;
  }
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => pickLanguage(readSaved(), typeof navigator === "undefined" ? undefined : navigator.language));
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try {
      localStorage.setItem(STORE, l);
    } catch {
      /* storage blocked: the choice just will not survive a reload */
    }
  }, []);
  const value = useMemo(() => ({ lang, setLang, t: ((key, vars) => translate(lang, key, vars)) as T }), [lang, setLang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useI18n must be used inside I18nProvider");
  return v;
}

export const useT = (): T => useI18n().t;

/** English or हिन्दी. Two buttons, the active one is filled. */
export function LanguageSwitch({ className = "" }: { className?: string }) {
  const { lang, setLang, t } = useI18n();
  return (
    <div role="group" aria-label={t("nav.language")} className={`inline-flex rounded-full bg-border/50 p-0.5 text-xs font-medium ${className}`}>
      {([["en", "EN"], ["hi", "हिन्दी"]] as const).map(([code, label]) => (
        <button key={code} type="button" aria-pressed={lang === code} lang={code} onClick={() => setLang(code)} className={`min-h-8 rounded-full px-3 transition ${lang === code ? "bg-primary text-on-primary shadow-soft" : "text-muted hover:text-text"}`}>{label}</button>
      ))}
    </div>
  );
}
