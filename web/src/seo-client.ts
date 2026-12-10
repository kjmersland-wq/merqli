import { useEffect } from "react";
import { useI18n } from "./i18n/I18nProvider";
import { LANGS, type Lang } from "./i18n/config";
import { stripLang } from "./i18n/locales.ts";
import pricing from "../../config/pricing.json";
import { providerData } from "./match";
import { headFor, pageOf, type Head } from "./seo";

function meta(selector: string, make: () => HTMLElement): HTMLElement {
  let el = document.head.querySelector<HTMLElement>(selector);
  if (!el) {
    el = make();
    document.head.appendChild(el);
  }
  return el;
}

function setMeta(attr: "name" | "property", key: string, content: string) {
  const el = meta(`meta[${attr}="${key}"]`, () => {
    const m = document.createElement("meta");
    m.setAttribute(attr, key);
    return m;
  });
  el.setAttribute("content", content);
}

function apply(h: Head) {
  document.title = h.title;
  setMeta("name", "description", h.description);
  setMeta("name", "robots", h.robots);
  setMeta("property", "og:title", h.title);
  setMeta("property", "og:description", h.description);
  setMeta("property", "og:image:alt", h.imageAlt);
  setMeta("property", "og:locale", h.locale);
  setMeta("name", "twitter:title", h.title);
  setMeta("name", "twitter:description", h.description);
  setMeta("name", "twitter:image", h.twitterImage);
  setMeta("property", "og:image", h.image);
  setMeta("name", "twitter:image:alt", h.imageAlt);

  document.head.querySelectorAll("link[rel='canonical'], link[rel='alternate'][hreflang]").forEach((n) => n.remove());
  document.head.querySelectorAll("meta[property='og:url'], meta[property='og:locale:alternate']").forEach((n) => n.remove());
  const add = (tag: "link" | "meta", attrs: Record<string, string>) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    document.head.appendChild(el);
  };
  if (h.canonical) {
    add("link", { rel: "canonical", href: h.canonical });
    add("meta", { property: "og:url", content: h.canonical });
  }
  for (const a of h.alternates) add("link", { rel: "alternate", hreflang: a.hreflang, href: a.href });
  for (const l of h.otherLocales) add("meta", { property: "og:locale:alternate", content: l });
  document.head.querySelectorAll("script[type='application/ld+json']").forEach((n) => n.remove());
  for (const block of h.jsonLd) {
    const el = document.createElement("script");
    el.type = "application/ld+json";
    el.textContent = JSON.stringify(block).replace(/</g, "\\u003c");
    document.head.appendChild(el);
  }
}

/** Keeps the title, description, canonical and hreflang tags in step with the page while navigating. */
export function useSeo(lang: Lang, pathname: string) {
  const { t } = useI18n();
  useEffect(() => {
    const page = pageOf(stripLang(pathname));
    const names = Object.fromEntries(providerData.providers.map((p) => [p.id, p.name]));
    const pro = { amountMinor: pricing.plans.pro.amount_minor, checkoutUrl: pricing.plans.pro.checkout_url };
    apply(headFor(lang, page, t, LANGS, names, pro));
  }, [lang, pathname, t]);
}
