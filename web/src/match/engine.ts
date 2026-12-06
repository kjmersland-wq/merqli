// Port of sdk/merqli/match/engine.py. Deterministic and free of provider-specific branches; the
// golden snapshot (sdk/tests/golden/personas_snapshot.json) is the contract between the two.

import { computeFee } from "./fees.ts";
import { ROLE_FOR, TAX_ADVICE_BONUS, makeAdvice } from "./tax.ts";
import type {
  Answers,
  AnswersInput,
  EntityType,
  FeeBreakdown,
  Provider,
  ProviderData,
  ProviderMatch,
  Reason,
  Recommendation,
  Role,
  Section,
  Status,
  TaxAdvice,
  Tri,
} from "./types.ts";

const BASE_SCORE = 50;
const FEE_MAX_POINTS = 30;
const FEATURE_YES_POINTS = 5;
const FEATURE_NO_POINTS = -15;
const NEEDS_CHECK_PENALTY = -15;
const ADAPTER_POINTS = { available: 5, planned: 2, none: 0 } as const;

function reason(
  code: string,
  message_key: string,
  extra: Partial<Omit<Reason, "code" | "message_key">> = {},
): Reason {
  return {
    code,
    message_key,
    params: extra.params ?? {},
    source_url: extra.source_url ?? null,
    points: extra.points ?? null,
  };
}

/** Same defaults and normalisation as the Python ``Answers`` model. */
export function normalizeAnswers(input: AnswersInput): Answers {
  const country = input.country ? input.country.toUpperCase() : null;
  if (country !== null && !/^[A-Z]{2}$/.test(country)) {
    throw new Error("country must be an ISO 3166-1 alpha-2 code");
  }
  const price = input.price_minor ?? 2900;
  if (!Number.isInteger(price) || price <= 0) throw new Error("price_minor must be a positive integer");
  return {
    country,
    entity: input.entity ?? null,
    sells: [...(input.sells ?? [])],
    price_minor: price,
    currency: (input.currency ?? "usd").toLowerCase(),
    billing: input.billing ?? "both",
    needs_license_keys: input.needs_license_keys ?? false,
    tax_handling:
      input.tax_handling ??
      (input.wants_mor === undefined ? "unsure" : input.wants_mor ? "mor" : "self"),
    monthly_sales: input.monthly_sales ?? null,
    buyers: input.buyers ?? "worldwide",
  };
}

/** ``[url, inherited]``: a group without its own source inherits the provider's primary source. */
export function sourceFor(p: Provider, group: string): [string | null, boolean] {
  const own: Record<string, string | null> = {
    fees: p.fees_source,
    entity: p.entity_source,
    countries: p.countries.source,
    products: p.products_source,
    site: p.site_source,
  };
  if (own[group]) return [own[group], false];
  for (const fallback of [
    p.fees_source,
    p.site_source,
    p.entity_source,
    p.products_source,
    p.countries.source,
  ]) {
    if (fallback) return [fallback, true];
  }
  return [null, true];
}

interface Evaluation {
  provider: Provider;
  hardNo: Reason[];
  checks: Reason[];
}

function statusOf(ev: Evaluation): Status {
  if (ev.hardNo.length) return "not_eligible";
  return ev.checks.length ? "needs_check" : "eligible";
}

function entityValue(p: Provider, a: Answers): [Tri | null, string | null] {
  if (a.entity === null) return [null, null];
  let value: Tri = p.entity[a.entity] ?? "check";
  let source = sourceFor(p, "entity")[0];
  const override = a.country ? p.entity_overrides[a.country] : undefined;
  if (override) {
    const overridden = override[a.entity as EntityType];
    if (overridden !== null && overridden !== undefined) {
      value = overridden;
      if (override.source) source = override.source;
    }
  }
  return [value, source];
}

function countryValue(p: Provider, a: Answers): Tri | null {
  if (a.country === null) return null;
  const rule = p.countries;
  if (rule.mode === "list") {
    if (rule.known_yes.includes(a.country)) return "yes";
    if (rule.known_no.includes(a.country)) return "no";
  }
  return rule.default;
}

function evaluate(p: Provider, a: Answers): Evaluation {
  const ev: Evaluation = { provider: p, hardNo: [], checks: [] };

  const [entity, entitySource] = entityValue(p, a);
  if (entity === null) {
    ev.checks.push(
      reason("entity_unknown", "match.reason.entity_unknown", {
        source_url: entitySource ?? sourceFor(p, "entity")[0],
      }),
    );
  } else if (entity === "no") {
    ev.hardNo.push(
      reason("entity_no", "match.reason.entity_no", {
        params: { entity: `t:match.entity.${a.entity}` },
        source_url: entitySource,
      }),
    );
  } else if (entity === "check") {
    ev.checks.push(
      reason("entity_check", "match.reason.entity_check", {
        params: { entity: `t:match.entity.${a.entity}` },
        source_url: entitySource,
      }),
    );
  }

  const country = countryValue(p, a);
  const countrySource = sourceFor(p, "countries")[0];
  if (country === null) {
    ev.checks.push(
      reason("country_unknown", "match.reason.country_unknown", { source_url: countrySource }),
    );
  } else if (country === "no") {
    ev.hardNo.push(
      reason("country_no", "match.reason.country_no", {
        params: { country: a.country ?? "" },
        source_url: countrySource,
      }),
    );
  } else if (country === "check") {
    ev.checks.push(
      reason("country_check", "match.reason.country_check", {
        params: { country: a.country ?? "" },
        source_url: countrySource,
      }),
    );
  }

  const productSource = sourceFor(p, "products")[0];
  for (const product of a.sells) {
    const value = p.products[product] ?? "check";
    if (value === "no") {
      ev.hardNo.push(
        reason("product_no", "match.reason.product_no", {
          params: { product: `t:match.product.${product}` },
          source_url: productSource,
        }),
      );
    } else if (value === "check") {
      ev.checks.push(
        reason("product_check", "match.reason.product_check", {
          params: { product: `t:match.product.${product}` },
          source_url: productSource,
        }),
      );
    }
  }
  return ev;
}

function neededFeatures(a: Answers): string[] {
  const needed: string[] = [];
  if (a.billing === "subscription" || a.billing === "both") needed.push("subscriptions");
  if (a.needs_license_keys) needed.push("license_keys");
  return needed;
}

/** Python's ``round``: halves go to the even neighbour (JS ``Math.round`` rounds them up). */
function roundHalfEven(x: number): number {
  const floor = Math.floor(x);
  const diff = x - floor;
  if (diff === 0.5) return floor % 2 === 0 ? floor : floor + 1;
  return Math.round(x);
}

function score(
  ev: Evaluation,
  a: Answers,
  fee: FeeBreakdown,
  cheapestMinor: number,
): [number, Reason[]] {
  const p = ev.provider;
  const reasons: Reason[] = [];
  let total = BASE_SCORE;

  let points: number;
  let feeKey: string;
  const quoteOnly = (fee.approximate_reason ?? "").split(",").includes("quote_only");
  if (fee.approximate) {
    points = Math.floor(FEE_MAX_POINTS / 2);
    feeKey = quoteOnly ? "match.score.fee_quote" : "match.score.fee_approx";
  } else {
    const feeMinor = fee.provider_fee.amount;
    points = feeMinor ? roundHalfEven((FEE_MAX_POINTS * cheapestMinor) / feeMinor) : FEE_MAX_POINTS;
    feeKey = "match.score.fee";
  }
  total += points;
  reasons.push(
    reason("fee_score", feeKey, {
      points,
      params: quoteOnly
        ? {}
        : {
            keep: `money:${fee.you_keep.amount}:${fee.you_keep.currency}`,
            fee: `money:${fee.provider_fee.amount}:${fee.provider_fee.currency}`,
          },
      source_url: sourceFor(p, "fees")[0],
    }),
  );

  const featuresSource = sourceFor(p, "features")[0];
  for (const feature of neededFeatures(a)) {
    const value = p.features[feature] ?? "check";
    const params = { feature: `t:match.feature.${feature}` };
    if (value === "yes") {
      total += FEATURE_YES_POINTS;
      reasons.push(
        reason("feature_yes", "match.score.feature_yes", {
          points: FEATURE_YES_POINTS,
          params,
          source_url: featuresSource,
        }),
      );
    } else if (value === "no") {
      total += FEATURE_NO_POINTS;
      reasons.push(
        reason("feature_no", "match.score.feature_no", {
          points: FEATURE_NO_POINTS,
          params,
          source_url: featuresSource,
        }),
      );
    } else {
      reasons.push(
        reason("feature_check", "match.score.feature_check", {
          points: 0,
          params,
          source_url: featuresSource,
        }),
      );
    }
  }

  const bonus = ADAPTER_POINTS[p.adapter_status];
  if (bonus) {
    total += bonus;
    reasons.push(reason("adapter", `match.score.adapter_${p.adapter_status}`, { points: bonus }));
  }
  if (statusOf(ev) === "needs_check") {
    total += NEEDS_CHECK_PENALTY;
    reasons.push(
      reason("needs_check_penalty", "match.score.needs_check", { points: NEEDS_CHECK_PENALTY }),
    );
  }
  return [Math.max(0, Math.min(100, total)), reasons];
}

function compare(x: ProviderMatch, y: ProviderMatch): number {
  const key = (m: ProviderMatch): [number, number, number, string] => [
    m.status === "eligible" ? 0 : 1,
    -(m.fit ?? 0),
    m.fee.provider_fee.amount,
    m.provider_id,
  ];
  const a = key(x);
  const b = key(y);
  for (let i = 0; i < 3; i++) {
    if (a[i] !== b[i]) return (a[i] as number) - (b[i] as number);
  }
  return a[3] < b[3] ? -1 : a[3] > b[3] ? 1 : 0;
}

export function recommend(input: AnswersInput, data: ProviderData): Recommendation {
  const answers = normalizeAnswers(input);
  const evals = data.providers.map((p) => evaluate(p, answers));
  const fees = new Map(
    evals.map((e) => [
      e.provider.id,
      computeFee(data, e.provider, { amount: answers.price_minor, currency: answers.currency }),
    ]),
  );

  const positive = evals
    .filter((e) => statusOf(e) !== "not_eligible")
    .map((e) => fees.get(e.provider.id) as FeeBreakdown)
    .filter((f) => !f.approximate)
    .map((f) => f.provider_fee.amount)
    .filter((n) => n > 0);
  const cheapest = positive.length ? Math.min(...positive) : 1;

  let advice: TaxAdvice | null = null;
  if (answers.tax_handling === "unsure") {
    const roleOpen = (role: Role) =>
      evals.some((e) => e.provider.role === role && statusOf(e) !== "not_eligible");
    advice = makeAdvice(
      answers,
      { merchant_of_record: roleOpen("merchant_of_record"), processor: roleOpen("processor") },
      evals.map((e) => ({
        provider_id: e.provider.id,
        role: e.provider.role,
        status: statusOf(e),
        fee: fees.get(e.provider.id) as FeeBreakdown,
      })),
      data,
    );
  }

  const matches: ProviderMatch[] = evals.map((ev) => {
    const p = ev.provider;
    const fee = fees.get(p.id) as FeeBreakdown;
    const common = {
      provider_id: p.id,
      name: p.name,
      role: p.role,
      adapter_status: p.adapter_status,
      review_time: p.review_time,
      fee,
    };
    const status = statusOf(ev);
    if (status === "not_eligible") {
      const first = ev.hardNo[0] as Reason;
      return {
        ...common,
        status,
        section: "not_available" as Section,
        fit: null,
        reasons: ev.hardNo,
        main_reason: first,
        verify_url: first.source_url,
      };
    }
    let [fit, scoreReasons] = score(ev, answers, fee, cheapest);
    if (advice && p.role === ROLE_FOR[advice.recommended]) {
      fit = Math.min(100, fit + TAX_ADVICE_BONUS);
      scoreReasons = [
        ...scoreReasons,
        reason("tax_advice", "match.score.tax_advice", {
          points: TAX_ADVICE_BONUS,
          params: { model: `t:match.tax.model.${advice.recommended}` },
        }),
      ];
    }
    const section: Section =
      answers.tax_handling !== "unsure" && p.role !== ROLE_FOR[answers.tax_handling]
        ? "other_model"
        : "main";
    const reasons = [...ev.checks, ...scoreReasons];
    if (section === "other_model") {
      reasons.unshift(reason("other_model", `match.reason.other_model_${p.role}`));
    }
    return {
      ...common,
      status,
      section,
      fit,
      reasons,
      main_reason: null,
      verify_url: ev.checks.length ? (ev.checks[0] as Reason).source_url : null,
    };
  });

  const main = matches.filter((m) => m.section === "main").sort(compare);
  const otherModel = matches.filter((m) => m.section === "other_model").sort(compare);
  const notAvailable = matches
    .filter((m) => m.section === "not_available")
    .sort((x, y) => (x.provider_id < y.provider_id ? -1 : x.provider_id > y.provider_id ? 1 : 0));
  return {
    answers,
    best: main.length ? (main[0] as ProviderMatch).provider_id : null,
    main,
    other_model: otherModel,
    not_available: notAvailable,
    excluded: data.excluded.map((x) => ({
      provider_id: x.id,
      name: x.name,
      reason: x.reason,
      source: x.source,
    })),
    verified_at: data.verified_at,
    tax_advice: advice,
  };
}
