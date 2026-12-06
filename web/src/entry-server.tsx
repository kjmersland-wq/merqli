// Build-time entry for the prerender (`vite build --ssr`). Never shipped to the browser.
import { renderToString } from "react-dom/server";
import { StaticRouter } from "react-router-dom";
import { App } from "./App";
import { LANGS, LOCALES, type Lang } from "./i18n/config";
import { PAGES, headFor, headHtml, sitemapXml, urlFor, type Page } from "./seo";

export function render(url: string): string {
  return renderToString(
    <StaticRouter location={url}>
      <App />
    </StaticRouter>,
  );
}

const tFor = (lang: Lang) => (key: string) => LOCALES[lang][key] ?? LOCALES.en[key] ?? key;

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
      url: `/${lang}${page ? `/${page}` : ""}`,
      head: headHtml(headFor(lang, page, tFor(lang), LANGS)),
    })),
  );
}

/** The 404 page: English, not indexed. Its address (`/xx`) has no language, so the app shows not-found. */
export function notFound(): { url: string; head: string } {
  return { url: "/xx", head: headHtml(headFor("en", null, tFor("en"), LANGS)) };
}

export const sitemap = (lastmod?: string) => sitemapXml(LANGS, lastmod);
export const canonicalUrls = () => routes().map((r) => urlFor(r.lang, r.page));
