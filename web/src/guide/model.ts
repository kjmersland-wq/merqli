// The guide for one provider, as data. A pure function over the provider rules (providers.json),
// so the guide cannot say something the data file does not. No DOM, no React: tests run it directly.
import type { Provider } from "../match/types.ts";

export const STEP_IDS = [
  "fit",
  "prepare",
  "account",
  "key",
  "connect",
  "test",
  "approval",
  "golive",
  "health",
] as const;
export type StepId = (typeof STEP_IDS)[number];

/** A link to the provider's own page. `label` is a locale key. The href always comes from the data file. */
export interface OfficialLink {
  href: string;
  label: string;
}

export interface WhoRow {
  /** Matches `connect.step.<id>.title` in the shared messages. */
  id: "key" | "product" | "webhook" | "secret" | "test_event" | "verify_event";
  by: "merqli" | "you";
  minutes: number;
}

export interface GuideStep {
  id: StepId;
  /** Our own estimate. Null where the wait is the provider's. */
  minutes: number | null;
  /** Picks the text: `guide.step.<id>.body.<variant>`. */
  variant: string;
  /** Commands shown with a Copy button. `<placeholders>` are marked with angle brackets. */
  commands: string[];
  links: OfficialLink[];
  /** Site checks the provider requires (ids of `scan.check.<id>.title`). */
  checklist: string[];
  cards: { number: string; note: string }[] | null;
  permissions: string[];
  /** Key prefix of a test key, when the data file knows it. */
  prefix: string | null;
  /** Permissions the provider's docs do not confirm, so the person checks them. */
  unverified: string[];
  /** Plain facts from the data file, shown as they are (the data is English only). */
  notes: string[];
  who: WhoRow[];
  golive: string[];
  reviewTime: Record<string, string> | null;
  /** Ids of `guide.stuck.<id>`. */
  stuck: string[];
}

export interface Guide {
  providerId: string;
  providerName: string;
  /** True when Merqli has an operations module for this provider (it can call the provider's API). */
  hasOps: boolean;
  steps: GuideStep[];
}

/** An operations module is registered exactly when the adapter is available (tested against Python). */
export const hasOps = (p: Provider): boolean => p.adapter_status === "available";

const httpsOnly = (value: unknown): string | null =>
  typeof value === "string" && value.startsWith("https://") ? value : null;

/** First named link that is a real URL. A value of "check" never counts. */
export function pickLink(links: Record<string, string>, names: string[]): string | null {
  for (const name of names) {
    const url = httpsOnly(links[name]);
    if (url) return url;
  }
  return null;
}

/** The permissions a key needs, the same way the CLI words them; unverified ones are left out. */
export function permissionList(perms: Record<string, unknown>): string[] {
  const scopes = perms.scopes;
  if (Array.isArray(scopes)) return scopes.map(String).filter((s) => !s.endsWith(":check"));
  return Object.entries(perms)
    .filter(([k, v]) => k !== "note" && typeof v === "string" && v !== "check")
    .map(([k, v]) => `${k}: ${v}`);
}

function addLink(out: OfficialLink[], href: string | null, label: string) {
  if (href && !out.some((l) => l.href === href)) out.push({ href, label });
}

export function buildGuide(p: Provider): Guide {
  const c = p.connect;
  if (!c) throw new Error(`${p.id} has no connect data`);
  const caps = c.capabilities;
  const ops = hasOps(p);
  const docs = c.sources[0] ?? p.site_source ?? null;
  const note = typeof c.test_env.note === "string" ? c.test_env.note : "";
  const separate =
    c.test_env.kind === "separate_environment" || /separate (account|environment)/i.test(note);

  const step = (id: StepId, rest: Partial<GuideStep>): GuideStep => ({
    id,
    minutes: null,
    variant: "default",
    commands: [],
    links: [],
    checklist: [],
    cards: null,
    permissions: [],
    prefix: null,
    unverified: [],
    notes: [],
    who: [],
    golive: [],
    reviewTime: null,
    stuck: [],
    ...rest,
  });

  // 1. Fit and site.
  const fitLinks: OfficialLink[] = [];
  addLink(fitLinks, p.site_source, "guide.link.rules");
  const fit = step("fit", {
    minutes: 3,
    commands: ["merqli check https://<your-site>"],
    links: fitLinks,
    checklist: p.site_requirements.filter((r) => r.level === "required").map((r) => r.id),
    stuck: ["bot_blocked", "site_not_public"],
  });

  // 2. Offline.
  const prepare = step("prepare", {
    minutes: 5,
    commands: ["merqli init", "merqli simulate"],
    stuck: ["simulate_route", "init_framework"],
  });

  // 3. Account.
  const signup = pickLink(c.links, ["signup_sandbox", "signup"]);
  const accountLinks: OfficialLink[] = [];
  addLink(accountLinks, signup, "guide.link.signup");
  if (!signup) addLink(accountLinks, docs, "guide.link.docs");
  const account = step("account", {
    minutes: 10,
    variant: separate ? "separate" : signup ? "default" : "docs_only",
    links: accountLinks,
    notes: separate && note ? [note] : [],
    stuck: [separate ? "separate_sandbox" : "account_review", "own_details"],
  });

  // 4. Key.
  const permissions = permissionList(c.key_permissions);
  const unverified = Object.entries(c.key_permissions)
    .filter(([k, v]) => k !== "note" && v === "check")
    .map(([k]) => k);
  const restricted = Array.isArray(c.key_permissions.unrestricted_key_prefixes);
  const keyLinks: OfficialLink[] = [];
  addLink(keyLinks, pickLink(c.links, ["keys_test", "keys", "dashboard_keys", "keys_help"]), "guide.link.keys");
  if (!keyLinks.length) addLink(keyLinks, docs, "guide.link.docs");
  const prefix = c.test_env.test_key_prefix;
  const keyNotes: string[] = [];
  if (typeof c.key_permissions.note === "string") keyNotes.push(c.key_permissions.note);
  const key = step("key", {
    minutes: 3,
    variant: restricted ? "restricted" : permissions.length ? "default" : "note_only",
    links: keyLinks,
    permissions,
    prefix: typeof prefix === "string" && prefix !== "check" ? prefix : null,
    unverified,
    notes: keyNotes,
    stuck: ["wrong_mode", "key_stays_local", ...(unverified.length ? ["scope_refused"] : [])],
  });

  // 5. Connect. "Merqli creates your webhook" only when the data says yes AND an ops module exists.
  const autoWebhook = ops && caps.webhook_create === "yes";
  const autoProduct = ops && caps.product_create === "yes";
  const autoSecret =
    ops && (caps.webhook_secret === "on_create" || caps.webhook_secret === "separate_call");
  const who: WhoRow[] = [
    { id: "key", by: "you", minutes: 3 },
    { id: "product", by: autoProduct ? "merqli" : "you", minutes: autoProduct ? 1 : 2 },
    { id: "webhook", by: autoWebhook ? "merqli" : "you", minutes: autoWebhook ? 1 : 3 },
    { id: "secret", by: autoSecret ? "merqli" : "you", minutes: 1 },
    { id: "test_event", by: "you", minutes: 1 },
    { id: "verify_event", by: "merqli", minutes: 1 },
  ];
  const connectLink: OfficialLink[] = [];
  addLink(connectLink, docs, "guide.link.docs");
  const testEvent = typeof caps.test_event_other === "string" ? caps.test_event_other : "";
  const connect = step("connect", {
    minutes: who.reduce((sum, r) => sum + r.minutes, 0),
    variant: caps.webhook_create !== "yes" ? "no_webhook_api" : autoWebhook ? "automated" : "manual",
    commands: [`merqli connect ${p.id}`],
    links: connectLink,
    who,
    notes: testEvent ? [testEvent] : [],
    stuck: ["webhook_not_public", "tunnel_changed", ...(caps.webhook_create !== "yes" ? ["no_webhook_api"] : [])],
  });

  // 6. Test purchase. Cards only when the data file lists verified ones.
  const cards = Array.isArray(c.test_cards) ? c.test_cards : null;
  const testLinks: OfficialLink[] = [];
  if (!cards) addLink(testLinks, docs, "guide.link.test_cards");
  const test = step("test", {
    minutes: 3,
    variant: cards ? "cards" : "no_cards",
    commands: [`merqli test-purchase ${p.id}`],
    cards,
    links: testLinks,
    stuck: ["no_event", "signature_failed", "tunnel_changed"],
  });

  // 7. Approval. The review is the provider's; we only say what the data says.
  const approvalLinks: OfficialLink[] = [];
  addLink(approvalLinks, pickLink(c.links, ["verification"]), "guide.link.review");
  addLink(approvalLinks, p.site_source, "guide.link.rules");
  const approval = step("approval", {
    variant: p.review_time ? "time" : "no_time",
    links: approvalLinks,
    checklist: p.site_requirements.filter((r) => r.level === "required").map((r) => r.id),
    reviewTime: p.review_time,
    stuck: ["review_rejected", "scan_again"],
  });

  // 8. Go live. Say so when the provider's own docs do not confirm the steps.
  const verified = c.golive_verified === "yes";
  const liveLinks: OfficialLink[] = [];
  addLink(liveLinks, pickLink(c.links, ["verification", "dashboard"]), "guide.link.golive");
  if (!liveLinks.length || !verified) addLink(liveLinks, docs, "guide.link.docs");
  const golive = step("golive", {
    minutes: 5,
    variant: verified ? "verified" : "unverified",
    commands: [`merqli golive ${p.id}`],
    links: liveLinks,
    golive: c.golive_manual,
    stuck: ["live_key_mode", "tunnel_changed"],
  });

  // 9. Health.
  const health = step("health", {
    minutes: 1,
    commands: [`merqli doctor ${p.id}`, `merqli doctor ${p.id} --badge billing-health.svg`],
    stuck: ["tunnel_changed", "doctor_red"],
  });

  return {
    providerId: p.id,
    providerName: p.name,
    hasOps: ops,
    steps: [fit, prepare, account, key, connect, test, approval, golive, health],
  };
}
