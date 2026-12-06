import assert from "node:assert/strict";
import { test } from "node:test";
import { PAGES, headFor, headHtml, pageOf, sitemapXml, urlFor } from "./seo.ts";

const t = (key: string) => `T(${key})`;
import { LANG_IDS } from "./i18n/locales.ts";
const LANGS = LANG_IDS;

test("pageOf maps paths to pages and rejects unknown ones", () => {
  assert.equal(pageOf(""), "");
  assert.equal(pageOf("/"), "");
  assert.equal(pageOf("/pricing"), "pricing");
  assert.equal(pageOf("/refund/"), "refund");
  assert.equal(pageOf("/nope"), null);
  assert.equal(pageOf("/app/signin"), null);
});

test("each page has its own canonical, hreflang alternates and x-default", () => {
  const h = headFor("no", "pricing", t, LANGS);
  assert.equal(h.canonical, "https://merqli.com/no/pricing");
  assert.deepEqual(h.alternates, [
    { hreflang: "en", href: "https://merqli.com/pricing" },
    { hreflang: "nb", href: "https://merqli.com/no/pricing" },
    { hreflang: "pl", href: "https://merqli.com/pl/pricing" },
    { hreflang: "sv", href: "https://merqli.com/sv/pricing" },
    { hreflang: "de", href: "https://merqli.com/de/pricing" },
    { hreflang: "x-default", href: "https://merqli.com/pricing" },
  ]);
  assert.equal(h.robots, "index, follow");
  assert.equal(h.locale, "nb_NO");
  assert.deepEqual(h.otherLocales, ["en_US", "pl_PL", "sv_SE", "de_DE"]);
  assert.equal(urlFor("en", ""), "https://merqli.com/");
  assert.equal(urlFor("en", "pricing"), "https://merqli.com/pricing");
  assert.equal(urlFor("no", "pricing"), "https://merqli.com/no/pricing");
  assert.equal(urlFor("pl", ""), "https://merqli.com/pl");
  assert.equal(urlFor("de", "guide/stripe"), "https://merqli.com/de/guide/stripe");
});

test("an unknown page is not indexed and has no canonical", () => {
  const h = headFor("en", null, t, LANGS);
  assert.equal(h.robots, "noindex");
  assert.equal(h.canonical, "");
  assert.ok(!headHtml(h).includes('rel="canonical"'));
});

test("head html escapes text", () => {
  const h = headFor("en", "", (k) => (k.endsWith("title") ? 'A "b" <c> & d' : "x"), LANGS);
  assert.ok(headHtml(h).includes("<title>A &quot;b&quot; &lt;c&gt; &amp; d</title>"));
});

test("sitemap lists every page in every language, each with alternates", () => {
  const xml = sitemapXml(LANGS);
  assert.equal(xml.match(/<loc>/g)?.length, PAGES.length * LANGS.length);
  assert.ok(xml.includes("<loc>https://merqli.com/pl/refund</loc>"));
  assert.ok(!xml.includes("merqli.com/en"), "no /en URL");
  assert.equal(xml.match(/<loc>/g)?.length, 80);
  assert.ok(xml.includes('hreflang="x-default" href="https://merqli.com/contact"'));
});

test("sitemap carries a lastmod only when given one", () => {
  assert.ok(!sitemapXml(LANGS).includes("<lastmod>"));
  assert.ok(sitemapXml(LANGS, "2026-12-06").includes("<lastmod>2026-12-06</lastmod>"));
});
