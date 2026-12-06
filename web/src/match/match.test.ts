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
  const ids = [...rec.main, ...rec.self_vat, ...rec.not_available].map((m) => m.provider_id);
  assert.ok(!ids.includes("lemon_squeezy"));
  assert.ok(rec.excluded.some((x) => x.provider_id === "lemon_squeezy"));
});
