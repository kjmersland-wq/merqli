// Build-time entry for the prerender (`vite build --ssr`). Never shipped to the browser.
import { renderToString } from "react-dom/server";
import { StaticRouter } from "react-router-dom";
import pricing from "../../config/pricing.json";
import { CONTACT } from "./contact";
import { App } from "./App";
import { LANGS, LOCALES, type Lang } from "./i18n/config";
import { providerData } from "./match";
import { LANG_META, localePath } from "./i18n/locales.ts";
import { PAGES, headFor, headHtml, sitemapXml, urlFor, type Page } from "./seo";

export function render(url: string): string {
  return renderToString(
    <StaticRouter location={url}>
      <App />
    </StaticRouter>,
  );
}

const pro = { amountMinor: pricing.plans.pro.amount_minor, checkoutUrl: pricing.plans.pro.checkout_url };
const names = Object.fromEntries(providerData.providers.map((p) => [p.id, p.name]));

const tFor = (lang: Lang) => (key: string, vars?: Record<string, string | number>) => {
  const text = LOCALES[lang][key] ?? LOCALES.en[key] ?? key;
  const all: Record<string, string | number> = { ...CONTACT, ...vars };
  return text.replace(/\{(\w+)\}/g, (m, n: string) => String(all[n] ?? m));
};

export interface Route {
  lang: Lang;
  page: Page;
  url: string;
  head: string;
}

/** Every public page in every language. */
export function routes(): Route[] {
  return LANGS.flatMap((lang) =>
    PAGES.map((page) => ({
      lang,
      page,
      url: localePath(lang, page ? `/${page}` : "/"),
      head: headHtml(headFor(lang, page, tFor(lang), LANGS, names, pro)),
    })),
  );
}

/** The 404 page: English, not indexed. Its address (`/xx`) has no language, so the app shows not-found. */
export function notFound(): { url: string; head: string } {
  return { url: "/xx", head: headHtml(headFor("en", null, tFor("en"), LANGS, names)) };
}

/** `<html lang>` for a language id (the Norwegian id `no` is written `nb`). */
export const htmlLangOf = (lang: Lang): string => LANG_META[lang].htmlLang;

export const sitemap = (lastmod?: string) => sitemapXml(LANGS, lastmod);
export const canonicalUrls = () => routes().map((r) => urlFor(r.lang, r.page));
