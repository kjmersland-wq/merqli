// Shapes streamed by POST /api/scan (see worker/api). Mirror merqli.scan.models, merqli.match
// readiness and merqli.core.check.

import type { Recommendation } from "../match";

export type CheckStatus = "pass" | "warn" | "fail" | "unknown";

export interface Evidence {
  url: string;
  snippet: string | null;
}

export interface CheckResult {
  id: string;
  status: CheckStatus;
  message_key: string;
  params: Record<string, string>;
  evidence: Evidence[];
  data: Record<string, string>;
}

export interface ScanResult {
  url: string;
  final_url: string | null;
  error: string | null;
  spa_shell: boolean;
  pages: string[];
  checks: CheckResult[];
  elapsed_ms: number;
}

export type ItemStatus = "ready" | "attention" | "blocked" | "unverified" | "manual";

export interface ReadinessItem {
  requirement: string;
  level: "required" | "recommended" | "manual";
  status: ItemStatus;
  checks: CheckResult[];
  note: string | null;
  copy_text: string | null;
  message_key: string | null;
  params: Record<string, string>;
}

export interface Readiness {
  provider_id: string;
  provider_name: string;
  items: ReadinessItem[];
  ready: number;
  total: number;
  blocked: number;
  verdict: "ready" | "almost" | "blocked" | "unverified";
  source_url: string | null;
  verified_at: string;
}

export interface Fix {
  check_id: string;
  severity: "blocker" | "recommended";
  title_key: string;
  message_key: string;
  params: Record<string, string>;
  blocks: string[];
  checklist_keys: string[];
  copy_text: string | null;
  source_url: string | null;
  evidence: Evidence[];
}

export interface CheckReport {
  recommendation: Recommendation;
  scan: ScanResult | null;
  readiness: Readiness[];
  fixes: Fix[];
}

export type ScanEvent =
  | { kind: "check"; check: CheckResult }
  | { kind: "done"; result: ScanResult }
  | { kind: "report"; report: CheckReport };
