// Types for the browser matcher. Shapes mirror the Python models (merqli.match) field for field,
// including snake_case names, so the golden snapshot can be compared directly.

export type Tri = "yes" | "no" | "check";
export type EntityType = "individual" | "sole_trader" | "company";
export const ENTITY_TYPES: EntityType[] = ["individual", "sole_trader", "company"];
export type ProductCategory =
  | "saas"
  | "downloadable_software"
  | "wordpress_plugin_theme"
  | "digital_content"
  | "ai_app"
  | "services"
  | "physical_goods"
  | "marketplace";
export const PRODUCT_CATEGORIES: ProductCategory[] = [
  "saas",
  "downloadable_software",
  "wordpress_plugin_theme",
  "digital_content",
  "ai_app",
  "services",
  "physical_goods",
  "marketplace",
];
export type Billing = "one_time" | "subscription" | "both";
export type Status = "eligible" | "needs_check" | "not_eligible";
export type Section = "main" | "other_model" | "not_available";
export type TaxHandling = "mor" | "self" | "unsure";
export type MonthlySales = "under_20" | "20_to_200" | "over_200";
export type Buyers = "mostly_home_country" | "eu" | "worldwide";
export type AdapterStatus = "available" | "planned" | "none";
export type Role = "merchant_of_record" | "processor";

export interface Money {
  amount: number;
  currency: string;
}

export interface AnswersInput {
  country?: string | null;
  entity?: EntityType | null;
  sells?: ProductCategory[];
  price_minor?: number;
  currency?: string;
  billing?: Billing;
  needs_license_keys?: boolean;
  tax_handling?: TaxHandling;
  monthly_sales?: MonthlySales | null;
  buyers?: Buyers;
  /** Accepted for one release: true means "mor", false means "self". */
  wants_mor?: boolean;
}

export interface Answers {
  country: string | null;
  entity: EntityType | null;
  sells: ProductCategory[];
  price_minor: number;
  currency: string;
  billing: Billing;
  needs_license_keys: boolean;
  tax_handling: TaxHandling;
  monthly_sales: MonthlySales | null;
  buyers: Buyers;
}

export interface Reason {
  code: string;
  message_key: string;
  params: Record<string, string>;
  source_url: string | null;
  points: number | null;
}

export interface FeeBreakdown {
  customer_pays: Money;
  provider_fee: Money;
  you_keep: Money;
  approximate: boolean;
  approximate_reason: string | null;
}

export interface ProviderMatch {
  provider_id: string;
  name: string;
  role: Role;
  status: Status;
  section: Section;
  fit: number | null;
  reasons: Reason[];
  main_reason: Reason | null;
  fee: FeeBreakdown;
  adapter_status: AdapterStatus;
  review_time: Record<string, string> | null;
  verify_url: string | null;
}

export interface ExcludedProvider {
  provider_id: string;
  name: string;
  reason: string;
  source: string;
}

export interface TaxExample {
  mor_provider_id: string;
  mor_fee: FeeBreakdown;
  processor_provider_id: string;
  processor_fee: FeeBreakdown;
  sales_per_month: number | null;
  yearly_gap: Money | null;
  gap_direction: "mor_costs_more" | "mor_costs_less" | null;
  approximate: boolean;
}

export interface TaxAdvice {
  recommended: "mor" | "self";
  confidence: "high" | "medium" | "low";
  reasons: Reason[];
  example: TaxExample | null;
}

export interface Recommendation {
  answers: Answers;
  best: string | null;
  main: ProviderMatch[];
  other_model: ProviderMatch[];
  not_available: ProviderMatch[];
  excluded: ExcludedProvider[];
  verified_at: string;
  tax_advice: TaxAdvice | null;
}

// -- provider data (as exported by scripts/export_web_data.py) --

export interface Fees {
  percent: string | null;
  fixed_usd: string | null;
  fixed_local: string | null;
  percent_on_top: string | null;
  builds_on: string | null;
  quote_only: boolean;
  note: string | null;
}

export interface Payout {
  summary: Record<string, string>;
  source: string;
}

export interface EntityOverride {
  individual: Tri | null;
  sole_trader: Tri | null;
  company: Tri | null;
  source: string | null;
  note: string | null;
}

export interface Requirement {
  id: string;
  level: "required" | "recommended" | "manual";
  note: string | null;
  copy_text: string | null;
  user_agent: string | null;
}

export interface Connect {
  capabilities: Record<string, string>;
  test_env: Record<string, unknown>;
  python_sdk: Record<string, unknown>;
  key_permissions: Record<string, unknown>;
  links: Record<string, string>;
  test_cards: "check" | { number: string; note: string }[];
  golive_manual: string[];
  golive_verified: Tri;
  sources: string[];
}

export interface Provider {
  id: string;
  name: string;
  role: Role;
  role_source: string | null;
  adapter_status: AdapterStatus;
  fees: Fees;
  fees_source: string | null;
  entity: Partial<Record<EntityType, Tri>>;
  entity_source: string | null;
  entity_overrides: Record<string, EntityOverride>;
  countries: {
    mode: "list" | "check";
    source: string | null;
    known_yes: string[];
    known_no: string[];
    default: Tri;
  };
  products: Partial<Record<ProductCategory, Tri>>;
  products_source: string | null;
  features: Record<string, Tri>;
  review_time: Record<string, string> | null;
  payout: Payout | null;
  connect: Connect | null;
  site_requirements: Requirement[];
  site_source: string | null;
  verified_at: string;
}

export interface TaxFact {
  summary: Record<string, string>;
  source: string;
  amount: number | null;
  currency: string | null;
  confidence: "verified" | "secondary" | "estimate";
}

export interface ProviderData {
  tax_context: Record<string, TaxFact>;
  providers: Provider[];
  excluded: { id: string; name: string; reason: string; source: string }[];
  verified_at: string;
}
