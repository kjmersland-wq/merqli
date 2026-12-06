import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { DEFAULT_LANG, LOCALES, type Lang } from "./config";

type Vars = Record<string, string | number>;
type Ctx = { lang: Lang; t: (key: string, vars?: Vars) => string };

const I18nContext = createContext<Ctx | null>(null);

export function I18nProvider({ lang, children }: { lang: Lang; children: ReactNode }) {
  const value = useMemo<Ctx>(
    () => ({
      lang,
      // Fall back to English, then to the key itself, so a missing string is visible but never crashes.
      // `{name}` placeholders are filled from `vars`.
      t: (key, vars) => {
        const text = LOCALES[lang][key] ?? LOCALES[DEFAULT_LANG][key] ?? key;
        return vars ? text.replace(/\{(\w+)\}/g, (m, name: string) => String(vars[name] ?? m)) : text;
      },
    }),
    [lang],
  );

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): Ctx {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside <I18nProvider>");
  return ctx;
}
