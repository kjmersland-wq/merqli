// Cross-language conformance: the TypeScript matcher must reproduce the Python golden snapshot
// exactly. Run with `npm test` (Node 22+, type stripping).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import providers from "../generated/providers.json" with { type: "json" };
import { recommend } from "./engine.ts";
import type { AnswersInput, ProviderData } from "./types.ts";

const golden = new URL("../../../sdk/tests/golden/", import.meta.url);
const read = (name: string): unknown => JSON.parse(readFileSync(new URL(name, golden), "utf8"));
const inputs = read("personas_input.json") as { id: string; answers: AnswersInput }[];
const snapshot = read("personas_snapshot.json") as { id: string; recommendation: unknown }[];
const data = providers as unknown as ProviderData;

test("there is a snapshot for every persona", () => {
  assert.deepEqual(
    snapshot.map((s) => s.id),
    inputs.map((p) => p.id),
  );
});

for (const persona of inputs) {
  test(`persona ${persona.id} matches the Python snapshot`, () => {
    const expected = snapshot.find((s) => s.id === persona.id)?.recommendation;
    assert.deepEqual(recommend(persona.answers, data), expected);
  });
}

test("fee example from the brief: 29 USD on Dodo keeps 27.44", () => {
  const rec = recommend({ country: "PL", entity: "individual", sells: ["saas"] }, data);
  const dodo = rec.main.find((m) => m.provider_id === "dodo");
  assert.equal(dodo?.fee.provider_fee.amount, 156);
  assert.equal(dodo?.fee.you_keep.amount, 2744);
});

test("a skipped country never becomes a silent yes", () => {
  const rec = recommend({ entity: "company" }, data);
  for (const m of rec.main) assert.notEqual(m.status, "eligible");
});

test("Lemon Squeezy is never ranked", () => {
  const rec = recommend({ country: "US", entity: "company" }, data);
  const ids = [...rec.main, ...rec.other_model, ...rec.not_available].map((m) => m.provider_id);
  assert.ok(!ids.includes("lemon_squeezy"));
  assert.ok(rec.excluded.some((x) => x.provider_id === "lemon_squeezy"));
});

test("tax advice matches the fixtures in the persona file", () => {
  const withExpect = read("personas_input.json") as {
    id: string;
    answers: AnswersInput;
    expect: { tax_advice: { recommended: string; confidence: string; reasons: string[] } | null };
  }[];
  for (const p of withExpect) {
    const advice = recommend(p.answers, data).tax_advice;
    if (p.expect.tax_advice === null) {
      assert.equal(advice, null, p.id);
    } else {
      assert.equal(advice?.recommended, p.expect.tax_advice.recommended, p.id);
      assert.equal(advice?.confidence, p.expect.tax_advice.confidence, p.id);
      assert.deepEqual(advice?.reasons.map((r) => r.code), p.expect.tax_advice.reasons, p.id);
    }
  }
});

test("wants_mor is accepted for one release and maps to tax_handling", () => {
  assert.equal(recommend({ wants_mor: true }, data).answers.tax_handling, "mor");
  assert.equal(recommend({ wants_mor: false }, data).answers.tax_handling, "self");
  assert.equal(recommend({ wants_mor: false, tax_handling: "unsure" }, data).answers.tax_handling, "unsure");
});

test("a quote-only fee is never the cheapest and offers no keep number to score", () => {
  const rec = recommend({ country: "PL", entity: "company", sells: ["saas"] }, data);
  const quote = rec.main.find((m) => m.provider_id === "fastspring");
  const fee = quote?.reasons.find((r) => r.code === "fee_score");
  assert.equal(quote?.fee.approximate_reason, "quote_only");
  assert.equal(fee?.message_key, "match.score.fee_quote");
  assert.deepEqual(fee?.params, {});
});

test("matcher sources have no provider-specific branch", () => {
  for (const file of ["engine.ts", "tax.ts", "fees.ts"]) {
    const text = readFileSync(new URL(file, import.meta.url), "utf8");
    for (const p of data.providers) {
      assert.ok(!text.includes(`"${p.id}"`) && !text.includes(`'${p.id}'`), `${file} mentions ${p.id}`);
    }
  }
});

test("every key used by the tax UI exists in every language", () => {
  const en = JSON.parse(readFileSync(new URL("../../../locales/en.json", import.meta.url), "utf8"));
  const enMsg = JSON.parse(readFileSync(new URL("../../../sdk/merqli/data/messages.en.json", import.meta.url), "utf8"));
  const E = { ...enMsg, ...en };
  const others = ["no", "pl", "sv", "de"].map((l) => ({
    l,
    m: {
      ...JSON.parse(readFileSync(new URL(`../../../sdk/merqli/data/messages.${l}.json`, import.meta.url), "utf8")),
      ...JSON.parse(readFileSync(new URL(`../../../locales/${l}.json`, import.meta.url), "utf8")),
    } as Record<string, string>,
  }));
  const keys = [
    ...["mor", "self", "unsure"].flatMap((c) => [`start.tax.${c}`, `start.tax.${c}.hint`, `match.tax.choice.${c}`]),
    ...["seller", "files", "refunds", "fee", "payout", "flex", "switch"].map((r) => `start.tax.row.${r}`),
    ...["seller", "files", "refunds", "fee", "flex", "switch"].flatMap((r) => [`start.tax.row.${r}.mor`, `start.tax.row.${r}.self`]),
    ...Object.keys(data.tax_context).map((k) => `start.tax.link.${k}`),
    "start.q.tax", "start.suggest.title", "start.suggest.switch", "start.suggest.back",
    "start.other_model.processor", "start.other_model.merchant_of_record",
    "start.role.processor", "start.role.merchant_of_record", "start.pricing_on_request",
    "start.monthly_sales", "start.buyers", "footer.disclaimer",
  ];
  for (const key of keys) {
    assert.ok(E[key], `en is missing ${key}`);
    for (const { l, m } of others) assert.ok(m[key], `${l} is missing ${key}`);
  }
});

test("freshness table matches Python and uses the 120 day limit", async () => {
  const { isStale, daysSince, STALE_AFTER_DAYS } = await import("./freshness.ts");
  assert.equal(STALE_AFTER_DAYS, 120);
  const cases = read("freshness_cases.json") as {
    verified_at: string;
    today: string;
    days: number;
    stale: boolean;
  }[];
  for (const c of cases) {
    const today = new Date(`${c.today}T12:00:00Z`);
    assert.equal(daysSince(c.verified_at, today), c.days, `${c.verified_at} -> ${c.today}`);
    assert.equal(isStale(c.verified_at, today), c.stale, `${c.verified_at} -> ${c.today}`);
  }
});

test("freshness UI strings exist in every language", () => {
  const en = JSON.parse(readFileSync(new URL("../../../locales/en.json", import.meta.url), "utf8"));
  for (const key of ["start.rules_checked", "start.stale", "start.stale.link"]) {
    assert.ok(en[key], key);
    for (const l of ["no", "pl", "sv", "de"]) {
      const m = JSON.parse(readFileSync(new URL(`../../../locales/${l}.json`, import.meta.url), "utf8"));
      assert.ok(m[key], `${l}: ${key}`);
    }
  }
});

test("the scan API base: workers.dev API by default, dev is local, an explicit value wins", async () => {
  const { apiBase } = await import("../start/api.ts");
  const api = "https://merqli-api.kjmersland.workers.dev";
  // Built site (merqli.com, www or workers.dev): VITE_API_BASE unset.
  assert.equal(apiBase(undefined, false), api);
  // Local dev is unchanged: same origin, the mock answers.
  assert.equal(apiBase(undefined, true), "");
  // An explicit value always wins, including the empty (same-origin) one.
  assert.equal(apiBase("", false), "");
  assert.equal(apiBase("https://api.example.test", false), "https://api.example.test");
});

test("money and dates are formatted exactly like Python (golden file)", async () => {
  const { formatDate, formatMoney } = await import("../start/format-core.ts");
  const cases = read("format_cases.json") as {
    money: { lang: "en" | "no" | "pl" | "sv" | "de"; amount: number; currency: string; text: string }[];
    dates: { lang: "en" | "no" | "pl" | "sv" | "de"; iso: string; text: string }[];
  };
  assert.equal(cases.money.length, 5 * 8 * 4);
  for (const c of cases.money) {
    assert.equal(formatMoney(c.lang, { amount: c.amount, currency: c.currency }), c.text, JSON.stringify(c));
  }
  for (const c of cases.dates) assert.equal(formatDate(c.lang, c.iso), c.text, JSON.stringify(c));
});

test("streamScan fails with ScanUnavailable instead of hanging", async () => {
  const { streamScan, ScanUnavailable } = await import("../start/api.ts");
  const answers = {} as never;
  const realFetch = globalThis.fetch;
  try {
    // 1. The API never answers (for example a dead Worker behind a proxy): times out.
    globalThis.fetch = ((_u: string, init: RequestInit) =>
      new Promise((_r, reject) => {
        init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      })) as never;
    await assert.rejects(
      streamScan("https://x.test", answers, () => {}, new AbortController().signal, { headersMs: 20, idleMs: 20 }),
      (e: Error) => e instanceof ScanUnavailable && e.message === "timeout",
    );
    // 2. The connection fails (Cloudflare error 1042 has no CORS headers): network.
    globalThis.fetch = (() => Promise.reject(new TypeError("Failed to fetch"))) as never;
    await assert.rejects(
      streamScan("https://x.test", answers, () => {}, new AbortController().signal),
      (e: Error) => e instanceof ScanUnavailable && e.message === "network",
    );
    // 3. An error status: http_<status>.
    globalThis.fetch = (async () => new Response("nope", { status: 404 })) as never;
    await assert.rejects(
      streamScan("https://x.test", answers, () => {}, new AbortController().signal),
      (e: Error) => e instanceof ScanUnavailable && e.message === "http_404",
    );
    // 4. The user's own abort still propagates as an abort, not as "unavailable".
    const ac = new AbortController();
    ac.abort();
    globalThis.fetch = ((_u: string, init: RequestInit) =>
      Promise.reject(init.signal?.aborted ? new DOMException("aborted", "AbortError") : new Error("x"))) as never;
    await assert.rejects(streamScan("https://x.test", answers, () => {}, ac.signal), (e: Error) => !(e instanceof ScanUnavailable));
  } finally {
    globalThis.fetch = realFetch;
  }
});
