// Who should handle VAT and sales tax: a Merchant of Record ("mor") or you ("self"). A port of
// sdk/merqli/match/tax.py; the golden snapshot keeps the two in step. No provider-specific branch.

import type {
  Answers,
  FeeBreakdown,
  ProviderData,
  ProductCategory,
  Reason,
  Role,
  TaxAdvice,
  TaxExample,
} from "./types.ts";
import { PRODUCT_CATEGORIES } from "./types.ts";

export type Model = "mor" | "self";

export const ROLE_FOR: Record<Model, Role> = { mor: "merchant_of_record", self: "processor" };
export const TAX_ADVICE_BONUS = 6;
const HIGH_CONFIDENCE_GAP = 4;
const MEDIUM_CONFIDENCE_GAP = 2;
// Stand-ins for the "monthly sales" buckets, only to illustrate a yearly fee gap.
const SALES_PER_MONTH: Record<string, number> = { under_20: 10, "20_to_200": 100, over_200: 400 };
const DIGITAL_AND_SERVICES: ProductCategory[] = PRODUCT_CATEGORIES.filter((c) => c !== "physical_goods");

interface Rule {
  id: string;
  leans: Model;
  points: (a: Answers) => number;
  sourceKey?: string;
}

export const RULES: Rule[] = [
  {
    id: "solo_entity",
    leans: "mor",
    points: (a) => (a.entity === "individual" || a.entity === "sole_trader" ? 2 : 0),
  },
  {
    id: "consumers_regions",
    leans: "mor",
    sourceKey: "eu_oss",
    points: (a) =>
      a.sells.some((s) => DIGITAL_AND_SERVICES.includes(s)) &&
      (a.buyers === "eu" || a.buyers === "worldwide")
        ? 2
        : 0,
  },
  {
    id: "low_volume",
    leans: "mor",
    points: (a) => (a.monthly_sales === "under_20" ? 2 : a.monthly_sales === "20_to_200" ? 1 : 0),
  },
  {
    id: "high_volume_company",
    leans: "self",
    points: (a) => (a.monthly_sales === "over_200" && a.entity === "company" ? 3 : 0),
  },
  {
    id: "subscriptions_regions",
    leans: "mor",
    points: (a) => (a.billing === "subscription" && a.buyers !== "mostly_home_country" ? 1 : 0),
  },
];

function mkReason(
  code: string,
  message_key: string,
  extra: { params?: Record<string, string>; points?: number | null; source_url?: string | null } = {},
): Reason {
  return {
    code,
    message_key,
    params: extra.params ?? {},
    source_url: extra.source_url ?? null,
    points: extra.points ?? null,
  };
}

export function adviseModel(
  answers: Answers,
  available: Record<Role, boolean>,
  data: ProviderData,
): [Model, "high" | "medium" | "low", Reason[]] {
  const hasMor = available.merchant_of_record;
  const hasProcessor = available.processor;
  if (hasMor !== hasProcessor) {
    const forced: Model = hasMor ? "mor" : "self";
    return [
      forced,
      "high",
      [mkReason("tax_forced", `match.tax.forced_${forced}`, { params: { model: `t:match.tax.model.${forced}` } })],
    ];
  }
  const score = { mor: 0, self: 0 };
  const fired: [(typeof RULES)[number], number][] = [];
  for (const rule of RULES) {
    const pts = rule.points(answers);
    if (pts) {
      score[rule.leans] += pts;
      fired.push([rule, pts]);
    }
  }
  const gap = Math.abs(score.mor - score.self);
  const winner: Model = score.self > score.mor ? "self" : "mor";
  const confidence = gap >= HIGH_CONFIDENCE_GAP ? "high" : gap >= MEDIUM_CONFIDENCE_GAP ? "medium" : "low";
  const toReason = ([rule, pts]: [Rule, number]): Reason =>
    mkReason(`tax_rule_${rule.id}`, `match.tax.rule.${rule.id}`, {
      params: { model: `t:match.tax.model.${rule.leans}` },
      points: pts,
      source_url: rule.sourceKey ? (data.tax_context[rule.sourceKey]?.source ?? null) : null,
    });
  // Array.prototype.sort is stable, matching Python's sorted().
  const byPoints = (x: [Rule, number], y: [Rule, number]) => y[1] - x[1];
  const reasons = [
    ...fired.filter((f) => f[0].leans === winner).sort(byPoints).map(toReason),
    ...fired.filter((f) => f[0].leans !== winner).sort(byPoints).map(toReason),
  ];
  if (score.mor === score.self) reasons.push(mkReason("tax_tie", "match.tax.tie"));
  return [winner, confidence, reasons];
}

export interface Candidate {
  provider_id: string;
  role: Role;
  status: string;
  fee: FeeBreakdown;
}

function pick(candidates: Candidate[], role: Role): Candidate | null {
  const pool = candidates.filter((c) => c.role === role && c.status !== "not_eligible");
  if (!pool.length) return null;
  const key = (c: Candidate): [number, number, number, string] => [
    c.status !== "eligible" ? 1 : 0,
    c.fee.approximate ? 1 : 0,
    c.fee.provider_fee.amount,
    c.provider_id,
  ];
  return pool.reduce((best, c) => {
    const a = key(c);
    const b = key(best);
    for (let i = 0; i < 3; i++) {
      if (a[i] !== b[i]) return (a[i] as number) < (b[i] as number) ? c : best;
    }
    return a[3] < b[3] ? c : best;
  });
}

export function buildExample(answers: Answers, candidates: Candidate[]): TaxExample | null {
  const mor = pick(candidates, "merchant_of_record");
  const proc = pick(candidates, "processor");
  if (!mor || !proc) return null;
  const approximate = mor.fee.approximate || proc.fee.approximate;
  const perMonth = answers.monthly_sales ? (SALES_PER_MONTH[answers.monthly_sales] ?? null) : null;
  let yearly_gap = null;
  let gap_direction: TaxExample["gap_direction"] = null;
  if (perMonth !== null && !approximate) {
    const diff = mor.fee.provider_fee.amount - proc.fee.provider_fee.amount;
    yearly_gap = { amount: Math.abs(diff) * perMonth * 12, currency: answers.currency };
    gap_direction = diff >= 0 ? "mor_costs_more" : "mor_costs_less";
  }
  return {
    mor_provider_id: mor.provider_id,
    mor_fee: mor.fee,
    processor_provider_id: proc.provider_id,
    processor_fee: proc.fee,
    sales_per_month: perMonth,
    yearly_gap,
    gap_direction,
    approximate,
  };
}

export function makeAdvice(
  answers: Answers,
  available: Record<Role, boolean>,
  candidates: Candidate[],
  data: ProviderData,
): TaxAdvice {
  const [recommended, confidence, reasons] = adviseModel(answers, available, data);
  return { recommended, confidence, reasons, example: buildExample(answers, candidates) };
}
