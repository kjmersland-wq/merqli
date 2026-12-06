import en from "../../../locales/en.json";
import nb from "../../../locales/nb.json";

export type Messages = Record<string, string>;

/** To add a language (e.g. Polish): drop locales/pl.json and add one line here. */
export const LOCALES = {
  en: en as Messages,
  nb: nb as Messages,
} as const;

export type Lang = keyof typeof LOCALES;

export const LANGS = Object.keys(LOCALES) as Lang[];
export const DEFAULT_LANG: Lang = "en";

export function isLang(value: string | undefined): value is Lang {
  return value !== undefined && value in LOCALES;
}
