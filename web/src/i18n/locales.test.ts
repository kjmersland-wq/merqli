import assert from "node:assert/strict";
import { test } from "node:test";
import { LANG_IDS, LANG_META, langOfPath, localePath, stripLang } from "./locales.ts";
import { langFromTag } from "./preference.ts";

test("localePath: English at the root, others prefixed", () => {
  assert.equal(localePath("en", "/pricing"), "/pricing");
  assert.equal(localePath("en", "/"), "/");
  assert.equal(localePath("pl", "/"), "/pl");
  assert.equal(localePath("pl", "/pricing"), "/pl/pricing");
  assert.equal(localePath("de", "guide/stripe"), "/de/guide/stripe");
});

test("stripLang and langOfPath", () => {
  assert.equal(stripLang("/pl/pricing"), "/pricing");
  assert.equal(stripLang("/pl"), "/");
  assert.equal(stripLang("/pricing"), "/pricing");
  assert.equal(stripLang("/nope/pricing"), "/nope/pricing");
  assert.equal(stripLang("/polish"), "/polish");
  assert.equal(langOfPath("/sv/docs"), "sv");
  assert.equal(langOfPath("/docs"), "en");
  assert.equal(langOfPath("/en/docs"), "en");
});

test("Norwegian uses the slug no but says nb in html lang and hreflang", () => {
  assert.equal(LANG_META.no.htmlLang, "nb");
  assert.equal(LANG_META.no.hreflang, "nb");
  assert.equal(LANG_META.no.ogLocale, "nb_NO");
  assert.deepEqual([...LANG_IDS], ["en", "no", "pl", "sv", "de"]);
});

test("browser language tags map to site languages", () => {
  assert.equal(langFromTag("nb-NO"), "no");
  assert.equal(langFromTag("nn"), "no");
  assert.equal(langFromTag("no"), "no");
  assert.equal(langFromTag("de-DE"), "de");
  assert.equal(langFromTag("sv_SE"), "sv");
  assert.equal(langFromTag("pl"), "pl");
  assert.equal(langFromTag("fr-FR"), null);
});
