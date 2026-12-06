import assert from "node:assert/strict";
import { test } from "node:test";
import { PAGES, headFor, headHtml, pageOf, sitemapXml, urlFor } from "./seo.ts";

const t = (key: string) => `T(${key})`;
const LANGS = ["en", "nb"];

test("pageOf maps paths to pages and rejects unknown ones", () => {
  assert.equal(pageOf(""), "");
  assert.equal(pageOf("/"), "");
  assert.equal(pageOf("/pricing"), "pricing");
  assert.equal(pageOf("/refund/"), "refund");
  assert.equal(pageOf("/nope"), null);
  assert.equal(pageOf("/app/signin"), null);
});

test("each page has its own canonical, hreflang alternates and x-default", () => {
  const h = headFor("nb", "pricing", t, LANGS);
  assert.equal(h.canonical, "https://merqli.com/nb/pricing");
  assert.deepEqual(h.alternates, [
    { hreflang: "en", href: "https://merqli.com/en/pricing" },
    { hreflang: "nb", href: "https://merqli.com/nb/pricing" },
    { hreflang: "x-default", href: "https://merqli.com/en/pricing" },
  ]);
  assert.equal(h.robots, "index, follow");
  assert.equal(urlFor("en", ""), "https://merqli.com/en");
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
  assert.ok(xml.includes("<loc>https://merqli.com/nb/refund</loc>"));
  assert.ok(xml.includes('hreflang="x-default" href="https://merqli.com/en/contact"'));
});

test("sitemap carries a lastmod only when given one", () => {
  assert.ok(!sitemapXml(LANGS).includes("<lastmod>"));
  assert.ok(sitemapXml(LANGS, "2026-12-06").includes("<lastmod>2026-12-06</lastmod>"));
});
