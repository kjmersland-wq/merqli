import providers from "../generated/providers.json";
import { recommend as run } from "./engine.ts";
import type { AnswersInput, ProviderData, Recommendation } from "./types.ts";

export * from "./types.ts";
export { computeFee } from "./fees.ts";
export { sourceFor } from "./engine.ts";
export { STALE_AFTER_DAYS, daysSince, isStale } from "./freshness.ts";

export const providerData = providers as unknown as ProviderData;

/** Match in the browser, from the bundled rules. Nothing leaves the page. */
export function recommend(input: AnswersInput): Recommendation {
  return run(input, providerData);
}
