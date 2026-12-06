// Page metadata shared by the browser (useSeo) and the build-time prerender (scripts/prerender.mjs).
// Pure functions only: no DOM, no Node APIs.

import { GUIDE_PROVIDERS } from "./guide/providers.ts";
import { DEFAULT_LANG, LANG_META, localePath, type Lang } from "./i18n/locales.ts";

export const SITE = "https://merqli.com";

/** Public pages, as the path after the language ("" is the home page). */
export const PAGES: Page[] = [
  "",
  "start",
  "pricing",
  "docs",
  "legal",
  "privacy",
  "terms",
  "refund",
  "contact",
  "guide",
  ...GUIDE_PROVIDERS.map((id) => `guide/${id}`),
];
export type Page = string;

export const DEFAULT_SEO_LANG: Lang = DEFAULT_LANG;

/** `"/pricing"` or `"/pricing/"` gives `"pricing"`; the home page gives `""`; anything else null. */
export function pageOf(rest: string): Page | null {
  const name = rest.replace(/^\/+|\/+$/g, "");
  return PAGES.includes(name) ? name : null;
}

/** English is at the root; other languages have a prefix. The home page has no trailing slash except in English. */
export function urlFor(lang: Lang, page: Page): string {
  return `${SITE}${localePath(lang, page ? `/${page}` : "/")}`;
}

export interface Head {
  title: string;
  description: string;
  /** Empty for pages that must not be indexed. */
  canonical: string;
  robots: string;
  locale: string;
  imageAlt: string;
  otherLocales: string[];
  alternates: { hreflang: string; href: string }[];
}

type T = (key: string, vars?: Record<string, string | number>) => string;

/** `t` must translate in the page's language. `langs` lists every language the site has. */
export function headFor(
  lang: Lang,
  page: Page | null,
  t: T,
  langs: readonly Lang[],
  names: Record<string, string> = {},
): Head {
  const locale = LANG_META[lang].ogLocale;
  const imageAlt = t("meta.og_image_alt");
  const otherLocales = langs.filter((l) => l !== lang).map((l) => LANG_META[l].ogLocale);
  if (page === null) {
    return {
      title: t("meta.notfound.title"),
      description: t("meta.notfound.description"),
      canonical: "",
      robots: "noindex",
      locale,
      imageAlt,
      otherLocales,
      alternates: [],
    };
  }
  // Guide pages per provider share one title and description with the provider name filled in.
  const guideId = page.startsWith("guide/") ? page.slice("guide/".length) : null;
  const key = page === "" ? "home" : guideId ? "guide.provider" : page;
  const vars = { provider: guideId ? (names[guideId] ?? guideId) : "" };
  const alternates = langs.map((l) => ({ hreflang: LANG_META[l].hreflang, href: urlFor(l, page) }));
  alternates.push({ hreflang: "x-default", href: urlFor(DEFAULT_SEO_LANG, page) });
  return {
    title: t(`meta.${key}.title`, vars),
    description: t(`meta.${key}.description`, vars),
    canonical: urlFor(lang, page),
    robots: "index, follow",
    locale,
    imageAlt,
    otherLocales,
    alternates,
  };
}

const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** The head tags for one page as HTML, used by the prerender. */
export function headHtml(h: Head): string {
  const out = [
    `<title>${esc(h.title)}</title>`,
    `<meta name="description" content="${esc(h.description)}" />`,
    `<meta name="robots" content="${esc(h.robots)}" />`,
  ];
  if (h.canonical) out.push(`<link rel="canonical" href="${esc(h.canonical)}" />`);
  for (const a of h.alternates) {
    out.push(`<link rel="alternate" hreflang="${esc(a.hreflang)}" href="${esc(a.href)}" />`);
  }
  out.push(
    `<meta property="og:title" content="${esc(h.title)}" />`,
    `<meta property="og:description" content="${esc(h.description)}" />`,
  );
  if (h.canonical) out.push(`<meta property="og:url" content="${esc(h.canonical)}" />`);
  out.push(`<meta property="og:image:alt" content="${esc(h.imageAlt)}" />`);
  out.push(`<meta property="og:locale" content="${esc(h.locale)}" />`);
  for (const l of h.otherLocales) out.push(`<meta property="og:locale:alternate" content="${esc(l)}" />`);
  return out.join("\n    ");
}

/** sitemap.xml with an hreflang alternate list for every URL. `lastmod` is a YYYY-MM-DD build date. */
export function sitemapXml(langs: readonly Lang[], lastmod?: string): string {
  const rows: string[] = [];
  for (const lang of langs) {
    for (const page of PAGES) {
      const links = [...langs, "x-default" as const]
        .map((l) => {
          const href = urlFor(l === "x-default" ? DEFAULT_SEO_LANG : l, page);
          const hl = l === "x-default" ? l : LANG_META[l].hreflang;
          return `    <xhtml:link rel="alternate" hreflang="${hl}" href="${href}" />`;
        })
        .join("\n");
      const mod = lastmod ? `    <lastmod>${lastmod}</lastmod>\n` : "";
      rows.push(`  <url>\n    <loc>${urlFor(lang, page)}</loc>\n${mod}${links}\n  </url>`);
    }
  }
  return (
    `<?xml version="1.0" encoding="UTF-8"?>\n` +
    `<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n` +
    rows.join("\n") +
    `\n</urlset>\n`
  );
}
