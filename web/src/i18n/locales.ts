// Language registry: the single source of truth. Pure module (no JSON imports) so that
// `node --experimental-strip-types` tests and the prerender can import it.
export const LANG_IDS = ["en", "no", "pl", "sv", "de"] as const;
export type Lang = (typeof LANG_IDS)[number];
export const DEFAULT_LANG: Lang = "en";
export const LANG_META: Record<
  Lang,
  { htmlLang: string; hreflang: string; ogLocale: string; intl: string; native: string }
> = {
  en: { htmlLang: "en", hreflang: "en", ogLocale: "en_US", intl: "en-US", native: "English" },
  no: { htmlLang: "nb", hreflang: "nb", ogLocale: "nb_NO", intl: "nb-NO", native: "Norsk" },
  pl: { htmlLang: "pl", hreflang: "pl", ogLocale: "pl_PL", intl: "pl-PL", native: "Polski" },
  sv: { htmlLang: "sv", hreflang: "sv", ogLocale: "sv_SE", intl: "sv-SE", native: "Svenska" },
  de: { htmlLang: "de", hreflang: "de", ogLocale: "de_DE", intl: "de-DE", native: "Deutsch" },
};
export const isLang = (v: string | undefined): v is Lang =>
  v !== undefined && (LANG_IDS as readonly string[]).includes(v);
/** "" for English, "/no" for Norwegian. */
export const langPrefix = (lang: Lang): string => (lang === DEFAULT_LANG ? "" : `/${lang}`); // i18n-ignore: the helper itself
/** localePath("pl", "/pricing") -> "/pl/pricing"; localePath("en", "/") -> "/"; localePath("pl", "/") -> "/pl". */
export function localePath(lang: Lang, path = "/"): string {
  const p = path === "/" ? "" : path.startsWith("/") ? path : `/${path}`;
  return `${langPrefix(lang)}${p}` || "/";
}
/** Remove a leading language segment: "/pl/pricing" -> "/pricing", "/pl" -> "/". */
export function stripLang(pathname: string): string {
  const m = /^\/(no|pl|sv|de)(?=\/|$)/.exec(pathname);
  return m ? pathname.slice(m[0].length) || "/" : pathname;
}
export function langOfPath(pathname: string): Lang {
  const m = /^\/(no|pl|sv|de)(?=\/|$)/.exec(pathname);
  return (m?.[1] as Lang | undefined) ?? DEFAULT_LANG;
}
