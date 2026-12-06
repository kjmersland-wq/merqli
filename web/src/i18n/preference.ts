// Client-only language preference helpers. Every storage access is guarded like theme.ts.
import { isLang, type Lang } from "./locales.ts";

const KEY = "merqli.lang";

export function rememberLang(lang: Lang): void {
  try {
    localStorage.setItem(KEY, lang);
  } catch {
    /* storage unavailable: the choice just is not remembered */
  }
}

export function readStoredLang(): Lang | null {
  try {
    const v = localStorage.getItem(KEY) ?? undefined;
    return isLang(v) ? v : null;
  } catch {
    return null;
  }
}

/** Maps a browser language tag ("nb-NO", "de") to a site language, or null when unsupported. */
export function langFromTag(tag: string): Lang | null {
  const primary = tag.toLowerCase().split(/[-_]/)[0] ?? "";
  if (primary === "nb" || primary === "nn" || primary === "no") return "no";
  return primary === "en" || primary === "pl" || primary === "sv" || primary === "de" ? primary : null;
}

/** The first browser language the site supports, or null. */
export function detectBrowserLang(): Lang | null {
  try {
    const tags = navigator.languages?.length ? navigator.languages : [navigator.language];
    for (const tag of tags) {
      const l = langFromTag(tag ?? "");
      if (l) return l;
    }
  } catch {
    /* no navigator */
  }
  return null;
}
