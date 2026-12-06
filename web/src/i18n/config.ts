import en from "../../../locales/en.json";
import nb from "../../../locales/nb.json";
// Match, scan, fix and report strings are shared with the Python SDK/CLI (one copy of every text).
import sdkEn from "../../../sdk/merqli/data/messages.en.json";
import sdkNb from "../../../sdk/merqli/data/messages.nb.json";

export type Messages = Record<string, string>;

/** To add a language (e.g. Polish): drop locales/pl.json and add one line here. */
export const LOCALES = {
  en: { ...sdkEn, ...en } as Messages,
  nb: { ...sdkNb, ...nb } as Messages,
} as const;

export type Lang = keyof typeof LOCALES;

export const LANGS = Object.keys(LOCALES) as Lang[];
export const DEFAULT_LANG: Lang = "en";

export function isLang(value: string | undefined): value is Lang {
  return value !== undefined && value in LOCALES;
}
