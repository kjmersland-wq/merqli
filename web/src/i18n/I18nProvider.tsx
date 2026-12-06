import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { CONTACT } from "../contact";
import { DEFAULT_LANG, LOCALES, type Lang } from "./config";
import { LANG_META, localePath } from "./locales.ts";

type Vars = Record<string, string | number>;
type Ctx = { lang: Lang; t: (key: string, vars?: Vars) => string; path: (p: string) => string };

const I18nContext = createContext<Ctx | null>(null);

export function I18nProvider({ lang, children }: { lang: Lang; children: ReactNode }) {
  const value = useMemo<Ctx>(
    () => ({
      lang,
      path: (p) => localePath(lang, p),
      // Fall back to English, then to the key itself, so a missing string is visible but never crashes.
      // `{name}` placeholders are filled from `vars`.
      t: (key, vars) => {
        const text = LOCALES[lang][key] ?? LOCALES[DEFAULT_LANG][key] ?? key;
        const all: Vars = { ...CONTACT, ...vars };
        return text.replace(/\{(\w+)\}/g, (m, name: string) => String(all[name] ?? m));
      },
    }),
    [lang],
  );

  useEffect(() => {
    document.documentElement.lang = LANG_META[lang].htmlLang;
  }, [lang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): Ctx {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside <I18nProvider>");
  return ctx;
}
