import en from "../../../locales/en.json";
import no from "../../../locales/no.json";
import pl from "../../../locales/pl.json";
import sv from "../../../locales/sv.json";
import de from "../../../locales/de.json";
// Match, scan, fix and report strings are shared with the Python SDK/CLI (one copy of every text).
import sdkEn from "../../../sdk/merqli/data/messages.en.json";
import sdkNo from "../../../sdk/merqli/data/messages.no.json";
import sdkPl from "../../../sdk/merqli/data/messages.pl.json";
import sdkSv from "../../../sdk/merqli/data/messages.sv.json";
import sdkDe from "../../../sdk/merqli/data/messages.de.json";
import { LANG_IDS, DEFAULT_LANG, isLang, type Lang } from "./locales.ts";

export type Messages = Record<string, string>;

/** To add a language: add it to locales.ts, drop the two catalogs and add one line here. */
export const LOCALES: Record<Lang, Messages> = {
  en: { ...sdkEn, ...en },
  no: { ...sdkNo, ...no },
  pl: { ...sdkPl, ...pl },
  sv: { ...sdkSv, ...sv },
  de: { ...sdkDe, ...de },
};

export const LANGS = LANG_IDS;
export { DEFAULT_LANG, isLang };
export type { Lang };
