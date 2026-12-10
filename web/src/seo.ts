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

/** Number of FAQ items on the home page (keys `home.faq.<n>.q` and `.a`); also the FAQPage structured data. */
export const FAQ_COUNT = 5;

/** What `headFor` needs from config/pricing.json to describe the paid offer in structured data. */
export interface ProOffer {
  amountMinor: number;
  /** The Polar checkout link; empty until it is set. */
  checkoutUrl: string;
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
  /** schema.org JSON-LD blocks for this page. */
  jsonLd: object[];
  /** Share image for Open Graph (1200x630) and the X card (1200x675), one per language. */
  image: string;
  twitterImage: string;
}

/** Share images are rendered per language by brand/build_og.py. */
export const OG_SIZE = { width: 1200, height: 630 } as const;
export function ogImageFor(lang: Lang, kind: "og" | "x" = "og"): string {
  return `${SITE}/og/${kind}-${lang}.png`;
}

type T = (key: string, vars?: Record<string, string | number>) => string;

/** `t` must translate in the page's language. `langs` lists every language the site has. */
export function headFor(
  lang: Lang,
  page: Page | null,
  t: T,
  langs: readonly Lang[],
  names: Record<string, string> = {},
  pro?: ProOffer,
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
      jsonLd: [],
      image: ogImageFor(lang),
      twitterImage: ogImageFor(lang, "x"),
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
    jsonLd: jsonLdFor(lang, page, t, names, pro),
    image: ogImageFor(lang),
    twitterImage: ogImageFor(lang, "x"),
  };
}

const REPO = "https://github.com/kjmersland-wq/merqli";

function breadcrumbName(page: Page, t: T, names: Record<string, string>): string {
  if (page.startsWith("guide/")) return names[page.slice(6)] ?? page.slice(6);
  const key: Record<string, string> = {
    start: "meta.start.crumb",
    pricing: "nav.pricing",
    docs: "nav.docs",
    guide: "nav.guide",
    legal: "footer.legal",
    privacy: "footer.privacy",
    terms: "footer.terms",
    refund: "footer.refund",
    contact: "footer.contact",
  };
  return t(key[page] ?? "nav.home");
}

/** Structured data: Organization, WebSite, SoftwareApplication and FAQPage on the home page, BreadcrumbList elsewhere. */
function jsonLdFor(lang: Lang, page: Page, t: T, names: Record<string, string>, pro?: ProOffer): object[] {
  const ctx = "https://schema.org";
  const offers: object[] = [{ "@type": "Offer", name: "Free", price: "0", priceCurrency: "EUR" }];
  if (pro) {
    offers.push({
      "@type": "Offer",
      name: t("pricing.plan.pro.name"),
      price: (pro.amountMinor / 100).toFixed(2),
      priceCurrency: "EUR",
      url: pro.checkoutUrl || urlFor(lang, "pricing"),
      ...(pro.checkoutUrl ? { availability: "https://schema.org/InStock" } : {}),
    });
  }
  const software = {
    "@context": ctx,
    "@type": "SoftwareApplication",
    name: "Merqli",
    applicationCategory: "DeveloperApplication",
    operatingSystem: "Any",
    description: t("meta.home.description"),
    url: urlFor(lang, ""),
    license: "https://opensource.org/licenses/MIT",
    inLanguage: LANG_META[lang].hreflang,
    offers,
  };
  if (page === "") {
    const faq = Array.from({ length: FAQ_COUNT }, (_, i) => ({
      "@type": "Question",
      name: t(`home.faq.${i + 1}.q`),
      acceptedAnswer: { "@type": "Answer", text: t(`home.faq.${i + 1}.a`) },
    }));
    return [
      {
        "@context": ctx,
        "@type": "Organization",
        name: "Merqli",
        url: SITE,
        logo: `${SITE}/android-chrome-512.png`,
        sameAs: [REPO],
      },
      { "@context": ctx, "@type": "WebSite", name: "Merqli", url: SITE, inLanguage: LANG_META[lang].hreflang },
      software,
      { "@context": ctx, "@type": "FAQPage", mainEntity: faq },
    ];
  }
  const crumbs: { name: string; url: string }[] = [{ name: t("nav.home"), url: urlFor(lang, "") }];
  if (page.startsWith("guide/")) crumbs.push({ name: t("nav.guide"), url: urlFor(lang, "guide") });
  crumbs.push({ name: breadcrumbName(page, t, names), url: urlFor(lang, page) });
  const out: object[] = [
    {
      "@context": ctx,
      "@type": "BreadcrumbList",
      itemListElement: crumbs.map((c, i) => ({ "@type": "ListItem", position: i + 1, name: c.name, item: c.url })),
    },
  ];
  if (page === "pricing") out.push(software);
  return out;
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
    `<meta name="twitter:title" content="${esc(h.title)}" />`,
    `<meta name="twitter:description" content="${esc(h.description)}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:image" content="${esc(h.twitterImage)}" />`,
    `<meta name="twitter:image:alt" content="${esc(h.imageAlt)}" />`,
  );
  if (h.canonical) out.push(`<meta property="og:url" content="${esc(h.canonical)}" />`);
  out.push(
    `<meta property="og:image" content="${esc(h.image)}" />`,
    `<meta property="og:image:width" content="${OG_SIZE.width}" />`,
    `<meta property="og:image:height" content="${OG_SIZE.height}" />`,
    `<meta property="og:image:type" content="image/png" />`,
  );
  out.push(`<meta property="og:image:alt" content="${esc(h.imageAlt)}" />`);
  out.push(`<meta property="og:locale" content="${esc(h.locale)}" />`);
  for (const l of h.otherLocales) out.push(`<meta property="og:locale:alternate" content="${esc(l)}" />`);
  for (const block of h.jsonLd) {
    // "<" is escaped so a string can never close the script element.
    const json = JSON.stringify(block).replace(/</g, "\\u003c");
    out.push(`<script type="application/ld+json">${json}</script>`);
  }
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
