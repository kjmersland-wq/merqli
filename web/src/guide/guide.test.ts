import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { test } from "node:test";
import en from "../../../locales/en.json" with { type: "json" };
import no from "../../../locales/no.json" with { type: "json" };
import pl from "../../../locales/pl.json" with { type: "json" };
import sv from "../../../locales/sv.json" with { type: "json" };
import de from "../../../locales/de.json" with { type: "json" };
import sdkEn from "../../../sdk/merqli/data/messages.en.json" with { type: "json" };
import sdkNo from "../../../sdk/merqli/data/messages.no.json" with { type: "json" };
import sdkPl from "../../../sdk/merqli/data/messages.pl.json" with { type: "json" };
import sdkSv from "../../../sdk/merqli/data/messages.sv.json" with { type: "json" };
import sdkDe from "../../../sdk/merqli/data/messages.de.json" with { type: "json" };
import { LANG_IDS, type Lang } from "../i18n/locales.ts";
import providers from "../generated/providers.json" with { type: "json" };
import type { Provider } from "../match/types.ts";
import { buildGuide, hasOps, STEP_IDS } from "./model.ts";
import { GUIDE_PROVIDERS } from "./providers.ts";
import { copyText, KEY_PATTERN, buildPrompt, type T } from "./prompt.ts";
import { currentStep, loadProgress, progressKey, saveProgress, toggleStep, type StorageLike } from "./progress.ts";

const LOCALES: Record<Lang, Record<string, string>> = {
  en: { ...sdkEn, ...en },
  no: { ...sdkNo, ...no },
  pl: { ...sdkPl, ...pl },
  sv: { ...sdkSv, ...sv },
  de: { ...sdkDe, ...de },
};
const all = providers.providers as unknown as Provider[];
const get = (id: string): Provider => {
  const p = all.find((x) => x.id === id);
  assert.ok(p, id);
  return p;
};
const tFor =
  (lang: Lang): T =>
  (key, vars) =>
    (LOCALES[lang][key] ?? key).replace(/\{(\w+)\}/g, (m, n: string) => String(vars?.[n] ?? m));

function strings(value: unknown, out = new Set<string>()): Set<string> {
  if (typeof value === "string") out.add(value);
  else if (Array.isArray(value)) value.forEach((v) => strings(v, out));
  else if (value && typeof value === "object") Object.values(value).forEach((v) => strings(v, out));
  return out;
}

test("every guide has the nine steps in order", () => {
  for (const id of GUIDE_PROVIDERS) {
    const guide = buildGuide(get(id));
    assert.deepEqual(guide.steps.map((s) => s.id), [...STEP_IDS], id);
  }
});

test("Merqli creates the webhook only when the data says yes AND an operations module exists", () => {
  for (const id of GUIDE_PROVIDERS) {
    const p = get(id);
    const connect = buildGuide(p).steps.find((s) => s.id === "connect")!;
    const expectAuto = hasOps(p) && p.connect!.capabilities.webhook_create === "yes";
    assert.equal(connect.variant === "automated", expectAuto, id);
    assert.equal(connect.who.find((r) => r.id === "webhook")!.by, expectAuto ? "merqli" : "you", id);
  }
  // Today no provider has operations, so every guide shows the manual steps.
  assert.ok(GUIDE_PROVIDERS.every((id) => !hasOps(get(id))));
  // With operations and the capability, the same function flips to automated.
  const dodo = structuredClone(get("dodo"));
  dodo.adapter_status = "available";
  const auto = buildGuide(dodo).steps.find((s) => s.id === "connect")!;
  assert.equal(auto.variant, "automated");
  // Operations without the capability stay manual (Freemius cannot create webhooks).
  const freemius = structuredClone(get("freemius"));
  freemius.adapter_status = "available";
  assert.equal(buildGuide(freemius).steps.find((s) => s.id === "connect")!.variant, "no_webhook_api");
});

test("every provider link in a guide comes from the data file and is https", () => {
  for (const id of GUIDE_PROVIDERS) {
    const p = get(id);
    const known = strings(p);
    for (const step of buildGuide(p).steps) {
      for (const link of step.links) {
        assert.ok(link.href.startsWith("https://"), `${id} ${link.href}`);
        assert.ok(known.has(link.href), `${id}: ${link.href} is not in the data file`);
      }
    }
  }
});

test("test cards come from test_cards, never from 'check'", () => {
  for (const id of GUIDE_PROVIDERS) {
    const p = get(id);
    const step = buildGuide(p).steps.find((s) => s.id === "test")!;
    if (p.connect!.test_cards === "check") {
      assert.equal(step.cards, null, id);
      assert.equal(step.variant, "no_cards", id);
    } else {
      assert.deepEqual(step.cards, p.connect!.test_cards, id);
      assert.equal(step.variant, "cards", id);
    }
  }
});

test("separate sandboxes, restricted keys and unverified go-live steps follow the data", () => {
  const variant = (id: string, step: string) => buildGuide(get(id)).steps.find((s) => s.id === step)!.variant;
  assert.equal(variant("paddle", "account"), "separate");
  assert.equal(variant("polar", "account"), "separate");
  assert.notEqual(variant("stripe", "account"), "separate");
  assert.equal(variant("stripe", "key"), "restricted");
  for (const id of GUIDE_PROVIDERS) {
    const live = buildGuide(get(id)).steps.find((s) => s.id === "golive")!;
    assert.equal(live.variant, get(id).connect!.golive_verified === "yes" ? "verified" : "unverified", id);
    assert.deepEqual(live.golive, get(id).connect!.golive_manual, id);
  }
});

test("unverified key permissions are never listed as required", () => {
  const polar = buildGuide(get("polar")).steps.find((s) => s.id === "key")!;
  assert.ok(!polar.permissions.some((p) => p.endsWith(":check")));
  assert.ok(polar.unverified.length > 0 || polar.permissions.length > 0);
});

test("every text a guide can show exists in English and Norwegian", () => {
  const needed = new Set<string>();
  for (const id of GUIDE_PROVIDERS) {
    for (const step of buildGuide(get(id)).steps) {
      needed.add(`guide.step.${step.id}.title`);
      needed.add(`guide.step.${step.id}.body.${step.variant}`);
      if (["fit", "prepare", "account", "key", "approval"].includes(step.id)) needed.add(`guide.step.${step.id}.see`);
      step.stuck.forEach((s) => needed.add(`guide.stuck.${s}`));
      step.links.forEach((l) => needed.add(l.label));
    }
  }
  for (const kind of ["folder", "key", "webhook", "card", "check", "shield"]) {
    needed.add(`guide.ill.${kind}.title`);
    needed.add(`guide.ill.${kind}.desc`);
  }
  for (const lang of LANG_IDS) {
    for (const key of needed) assert.ok(LOCALES[lang][key], `${lang}: missing ${key}`);
  }
});

test("the copied prompts match their snapshots and hold no secrets", () => {
  const out: Record<string, string> = {};
  for (const lang of LANG_IDS) {
    for (const id of GUIDE_PROVIDERS) {
      const p = get(id);
      const text = buildPrompt(tFor(lang), { lang, providerId: id, providerName: p.name });
      out[`${lang}/${id}`] = text;
      assert.ok(!KEY_PATTERN.test(text), `${lang}/${id} looks like it holds a key`);
      for (const tool of ["merqli_init_plan", "merqli_connect_plan", "merqli_doctor", "merqli_golive_plan"]) {
        assert.ok(text.includes(tool), `${lang}/${id}: ${tool}`);
      }
      assert.ok(text.includes(`merqli connect ${id}`));
      // No address except our own project and guide.
      const urls = text.match(/https?:\/\/[^\s)]+/g) ?? [];
      for (const url of urls) {
        assert.ok(url.startsWith("https://github.com/kjmersland-wq/merqli") || url.startsWith("https://merqli.com/"), url);
      }
      assert.ok(!text.includes("{"), `${lang}/${id} has an unfilled placeholder`);
    }
  }
  const file = new URL("./__snapshots__/prompts.json", import.meta.url);
  if (process.env.UPDATE_SNAPSHOT || !existsSync(file)) {
    writeFileSync(file, JSON.stringify(out, null, 1) + "\n");
  }
  assert.deepEqual(out, JSON.parse(readFileSync(file, "utf8")));
});

test("a prompt shares the site address only when one was typed", () => {
  const base = { lang: "en" as const, providerId: "dodo", providerName: "Dodo Payments" };
  const without = buildPrompt(tFor("en"), base);
  assert.ok(!without.includes("My site"));
  const withUrl = buildPrompt(tFor("en"), { ...base, siteUrl: "https://my-app.example", facts: ["Country: PL"] });
  assert.ok(withUrl.includes("My site: https://my-app.example"));
  assert.ok(withUrl.includes("- Country: PL"));
});

test("the key pattern catches keys", () => {
  for (const k of ["sk_test_51Habcdefghij", "rk_live_abcdefgh1234", "whsec_abcdefgh1234==", "dodo_test_abcdefghijklmnop1234"]) {
    assert.ok(KEY_PATTERN.test(`here: ${k}`), k);
  }
});

function fakeStorage(initial: Record<string, string> = {}): StorageLike & { data: Record<string, string> } {
  const data = { ...initial };
  return {
    data,
    getItem: (k) => data[k] ?? null,
    setItem: (k, v) => void (data[k] = v),
    removeItem: (k) => void delete data[k],
  };
}

test("progress is saved per provider in local storage and can be reset", () => {
  const s = fakeStorage();
  assert.deepEqual(loadProgress(s, "dodo"), []);
  let done = toggleStep([], "key");
  done = toggleStep(done, "fit");
  assert.deepEqual(done, ["fit", "key"]);
  saveProgress(s, "dodo", done);
  assert.deepEqual(loadProgress(s, "dodo"), ["fit", "key"]);
  assert.deepEqual(loadProgress(s, "stripe"), []);
  assert.ok(progressKey("dodo") in s.data);
  assert.equal(currentStep(done), 2);
  assert.equal(currentStep([...STEP_IDS]), STEP_IDS.length);
  saveProgress(s, "dodo", toggleStep(done, "key"));
  assert.deepEqual(loadProgress(s, "dodo"), ["fit"]);
  saveProgress(s, "dodo", []);
  assert.deepEqual(s.data, {});
});

test("progress survives bad or unavailable storage", () => {
  assert.deepEqual(loadProgress(fakeStorage({ [progressKey("dodo")]: "{not json" }), "dodo"), []);
  assert.deepEqual(loadProgress(fakeStorage({ [progressKey("dodo")]: '["nope","fit"]' }), "dodo"), ["fit"]);
  assert.deepEqual(loadProgress(null, "dodo"), []);
  const throwing: StorageLike = {
    getItem: () => {
      throw new Error("denied");
    },
    setItem: () => {
      throw new Error("denied");
    },
    removeItem: () => {
      throw new Error("denied");
    },
  };
  assert.deepEqual(loadProgress(throwing, "dodo"), []);
  assert.doesNotThrow(() => saveProgress(throwing, "dodo", ["fit"]));
});

test("copyText reports success only when the clipboard took the text", async () => {
  let copied = "";
  assert.equal(await copyText("npm i", { writeText: async (t) => void (copied = t) }), true);
  assert.equal(copied, "npm i");
  assert.equal(await copyText("x", { writeText: async () => Promise.reject(new Error("denied")) }), false);
  assert.equal(await copyText("x", null), false);
});
