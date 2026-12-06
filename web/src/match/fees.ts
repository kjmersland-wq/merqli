// Fee math in integer minor units. Rates arrive as decimal strings ("2.9") and are handled with
// BigInt at a fixed scale, so there is no floating point anywhere near money.

import type { FeeBreakdown, Money, Provider, ProviderData } from "./types.ts";

const SCALE = 1_000_000n; // six decimal places of a minor unit

function scaled(text: string): bigint {
  const [whole = "0", frac = ""] = text.split(".");
  return BigInt(whole) * SCALE + BigInt(frac.padEnd(6, "0").slice(0, 6));
}

function feeScaled(
  data: ProviderData,
  provider: Provider,
  price: Money,
  notes: string[],
  depth = 0,
): bigint {
  if (depth > 3) throw new Error("fees.builds_on is nested too deeply");
  const fees = provider.fees;
  let total = 0n;
  if (fees.quote_only) notes.push("quote_only");
  if (fees.builds_on) {
    const base = data.providers.find((p) => p.id === fees.builds_on);
    if (!base) throw new Error(`unknown provider ${fees.builds_on}`);
    total += feeScaled(data, base, price, notes, depth + 1);
  }
  const amount = BigInt(price.amount);
  if (fees.percent !== null) total += (amount * scaled(fees.percent)) / 100n;
  if (fees.percent_on_top !== null) total += (amount * scaled(fees.percent_on_top)) / 100n;
  if (fees.fixed_usd !== null) {
    if (price.currency === "usd") total += scaled(fees.fixed_usd) * 100n;
    else notes.push("fixed_other_currency");
  }
  if (fees.fixed_local !== null && fees.fixed_usd === null) notes.push("fixed_local");
  return total;
}

export function computeFee(data: ProviderData, provider: Provider, price: Money): FeeBreakdown {
  const notes: string[] = [];
  const total = feeScaled(data, provider, price, notes);
  const fee = Number((total + SCALE / 2n) / SCALE); // round half up (amounts are never negative)
  const reason = [...new Set(notes)].sort().join(",");
  return {
    customer_pays: price,
    provider_fee: { amount: fee, currency: price.currency },
    you_keep: { amount: price.amount - fee, currency: price.currency },
    approximate: reason !== "",
    approximate_reason: reason || null,
  };
}
