import { useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import type { ProviderMatch, Recommendation, TaxHandling } from "../match";
import { ConnectPanel } from "./ConnectPanel";
import { Freshness } from "./Freshness";
import { TaxSuggestion } from "./TaxSuggestion";
import { formatDate, formatMoney, renderMessage } from "./format";
import type { CheckReport, CheckResult, ItemStatus, Readiness, ReadinessItem, ScanResult } from "./types";

export type ScanPhase = "idle" | "running" | "done" | "error";

export interface ScanState {
  phase: ScanPhase;
  checks: CheckResult[];
  result: ScanResult | null;
  report: CheckReport | null;
  error: string | null;
}

export const TOTAL_CHECKS = 18;

const MARK: Record<ItemStatus, string> = {
  ready: "✓",
  attention: "!",
  blocked: "✕",
  unverified: "?",
  manual: "–",
};
const STATUS_CLASS: Record<ItemStatus, string> = {
  ready: "ok",
  attention: "warn",
  blocked: "bad",
  unverified: "dim",
  manual: "dim",
};
const CHECK_TO_ITEM: Record<CheckResult["status"], ItemStatus> = {
  pass: "ready",
  warn: "attention",
  fail: "blocked",
  unknown: "unverified",
};

function isQuoteOnly(fee: { approximate_reason: string | null }): boolean {
  return (fee.approximate_reason ?? "").split(",").includes("quote_only");
}

function Mark({ status, label }: { status: ItemStatus; label: string }) {
  return (
    <span className={`mark mark-${STATUS_CLASS[status]}`}>
      <span aria-hidden="true">{MARK[status]}</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}

function SourceLink({ url }: { url: string | null }) {
  const { t } = useI18n();
  if (!url) return null;
  return (
    <a href={url} target="_blank" rel="noreferrer noopener">
      {t("start.source")}
    </a>
  );
}

function ProviderReasons({ match }: { match: ProviderMatch }) {
  const { lang, t } = useI18n();
  return (
    <ul className="reasons">
      {match.reasons.map((r, i) => (
        <li key={`${r.code}-${i}`}>
          {renderMessage(lang, r.message_key, r.params)}{" "}
          <SourceLink url={r.source_url} />
        </li>
      ))}
      {match.fee.approximate && match.fee.approximate_reason && (
        <li className="muted">
          {match.fee.approximate_reason
            .split(",")
            .map((code) => t(`match.approx.${code}`))
            .join(" ")}
        </li>
      )}
    </ul>
  );
}

function RoleBadge({ rec, match }: { rec: Recommendation; match: ProviderMatch }) {
  const { t } = useI18n();
  const handling = rec.answers.tax_handling;
  const show = handling === "unsure" || (handling === "self" && match.role === "merchant_of_record");
  if (!show) return null;
  return <span className="badge badge-neutral">{t(`start.role.${match.role}`)}</span>;
}

function StatusBadge({ match }: { match: ProviderMatch }) {
  const { t } = useI18n();
  const cls = match.status === "eligible" ? "badge-success" : "badge-warning";
  return <span className={`badge ${cls}`}>{t(`match.status.${match.status}`)}</span>;
}

function ReadinessBlock({ r, open }: { r: Readiness; open: boolean }) {
  const { lang, t } = useI18n();
  return (
    <details className="readiness" open={open}>
      <summary>
        <span className="readiness-name">{t("start.readiness.for", { provider: r.provider_name })}</span>
        <span className={`verdict verdict-${r.verdict}`}>
          {r.items.length
            ? t("readiness.score", { ready: r.ready, total: r.total })
            : t("readiness.no_requirements")}
        </span>
      </summary>
      {r.items.length > 0 && (
        <>
          <p>{t(`readiness.verdict.${r.verdict}`, { provider: r.provider_name })}</p>
          <ul className="check-list">
            {r.items.map((item: ReadinessItem) => {
              const check = item.checks[0];
              const title = check
                ? t(`scan.check.${check.id}.title`)
                : t(`readiness.manual.${item.requirement}.title`);
              const detail = check
                ? renderMessage(lang, item.message_key ?? check.message_key, { ...check.params, provider: r.provider_name })
                : t(item.message_key ?? "readiness.no_check");
              return (
                <li key={item.requirement}>
                  <Mark status={item.status} label={t(`readiness.status.${item.status}`)} />
                  <div>
                    <strong>{title}</strong>
                    <p className="muted small">{detail}</p>
                    {check?.evidence[0]?.snippet && (
                      <p className="evidence small">&ldquo;{check.evidence[0].snippet}&rdquo;</p>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {r.source_url && (
        <p className="small">
          <a href={r.source_url} target="_blank" rel="noreferrer noopener">
            {t("report.provider_rules")}
          </a>
        </p>
      )}
      <p className="muted small">{t("report.rules_checked", { date: formatDate(lang, r.verified_at) })}</p>
    </details>
  );
}

export function ScanView({ scan, hasUrl, onAgain }: { scan: ScanState; hasUrl: boolean; onAgain: () => void }) {
  const { lang, t } = useI18n();
  if (!hasUrl) return <p className="muted">{t("start.scan.none")}</p>;
  const done = scan.checks.length;
  return (
    <div>
      {scan.phase === "running" && (
        <div role="status" aria-live="polite">
          <p>
            <strong>{t("start.scan.title")}</strong>{" "}
            <span className="muted">{t("start.scan.progress", { done, total: TOTAL_CHECKS })}</span>
          </p>
          <progress className="progress" max={TOTAL_CHECKS} value={done} aria-label={t("start.scan.title")} />
        </div>
      )}
      {scan.phase === "error" && (
        <div className="notice" role="alert">
          <p>{t(scan.error === "rate_limited" ? "start.scan.rate_limited" : "start.scan.unavailable")}</p>
          <button className="btn btn-secondary" type="button" onClick={onAgain}>
            {t("start.scan.again")}
          </button>
        </div>
      )}
      {scan.phase === "running" && (
        <ul className="check-list live">
          {scan.checks.map((c) => (
            <li key={c.id}>
              <Mark status={CHECK_TO_ITEM[c.status]} label={t(`scan.status.${c.status}`)} />
              <div>
                <strong>{t(`scan.check.${c.id}.title`)}</strong>
                <p className="muted small">{renderMessage(lang, c.message_key, c.params)}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
      {scan.result?.error && (
        <div className="notice" role="alert">
          <p>{t(`scan.error.${scan.result.error}`)}</p>
        </div>
      )}
    </div>
  );
}

interface ResultsProps {
  rec: Recommendation;
  scan: ScanState;
  hasUrl: boolean;
  /** The address the person typed, if any. Shared with the prompt only because they typed it. */
  siteUrl?: string;
  onAgain: () => void;
  onRestart: () => void;
  onTaxChange: (handling: TaxHandling) => void;
  onCopy: () => Promise<boolean>;
  headingRef: React.RefObject<HTMLHeadingElement | null>;
  improved: string[] | null;
}

export function Results({ rec, scan, hasUrl, siteUrl, onAgain, onRestart, onTaxChange, onCopy, headingRef, improved }: ResultsProps) {
  const { lang, t } = useI18n();
  const [copied, setCopied] = useState(false);
  const best = rec.main.find((m) => m.provider_id === rec.best);
  const others = [...rec.main.filter((m) => m.provider_id !== rec.best), ...rec.other_model];
  const report = scan.report;
  const readiness = (id: string) => report?.readiness.find((r) => r.provider_id === id);

  const copy = async () => {
    if (await onCopy()) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <section className="results" aria-labelledby="results-title">
      <h2 id="results-title" tabIndex={-1} ref={headingRef}>
        {t("start.results.title")}
      </h2>
      <p className="muted small">
        {t("report.rules_checked", { date: formatDate(lang, rec.verified_at) })}
      </p>

      <TaxSuggestion rec={rec} onTaxChange={onTaxChange} />

      {best ? (
        <article className="card best-card" aria-labelledby="best-name">
          <span className="eyebrow">{t("start.best")}</span>
          <h3 id="best-name">{best.name}</h3>
          <p className="best-meta">
            <StatusBadge match={best} />
            <RoleBadge rec={rec} match={best} />
            {readiness(best.provider_id)?.items.length ? (
              <span>
                {t("start.hero.line", {
                  status: t(`match.status.${best.status}`),
                  ready: readiness(best.provider_id)?.ready ?? 0,
                  total: readiness(best.provider_id)?.total ?? 0,
                })}
              </span>
            ) : null}
            <span className="fit">{t("start.fit", { fit: best.fit ?? 0 })}</span>
            {best.review_time && <span className="muted">{t("start.review_time", { time: best.review_time[lang] ?? best.review_time.en })}</span>}
          </p>
          <p className="keep">
            {isQuoteOnly(best.fee) ? (
              <strong>{t("start.pricing_on_request")}</strong>
            ) : (
              <>
                <strong className="num">
                  {t("start.keep_line", {
                    price: formatMoney(lang, best.fee.customer_pays),
                    keep: formatMoney(lang, best.fee.you_keep),
                  })}
                </strong>{" "}
                <span className="muted">&middot; {t("report.fee_short", { fee: formatMoney(lang, best.fee.provider_fee) })}</span>
              </>
            )}
          </p>
          <Freshness providerId={best.provider_id} />
          <p className="muted small">{t("start.fit_note")}</p>
          <p className="muted small">{t("start.fee_note")}</p>
          <details>
            <summary>{t("start.why")}</summary>
            <ProviderReasons match={best} />
          </details>
          {best.status === "needs_check" && best.verify_url && (
            <p className="small">
              <a href={best.verify_url} target="_blank" rel="noreferrer noopener">
                {t("start.verify")}
              </a>
            </p>
          )}
          <ConnectPanel match={best} answers={rec.answers} siteUrl={siteUrl} />
        </article>
      ) : (
        <div className="notice">
          <p>{t("report.no_best")}</p>
        </div>
      )}

      <div className="card scan-card" aria-labelledby="readiness-title">
        <h3 id="readiness-title">{t("start.readiness.title")}</h3>
        <ScanView scan={scan} hasUrl={hasUrl} onAgain={onAgain} />
        {report && report.readiness.length > 0 && (
          <div className="readiness-list">
            {report.readiness.map((r) => (
              <ReadinessBlock key={r.provider_id} r={r} open={r.provider_id === rec.best} />
            ))}
          </div>
        )}
        {scan.phase === "done" && report && (
          <>
            {improved && (
              <p role="status" className="improved">
                {improved.length
                  ? `${t("start.improved", { count: improved.length })}: ${improved.join(", ")}`
                  : t("start.improved.none")}
              </p>
            )}
            <h4>{t("start.fixes.title")}</h4>
            {report.fixes.length === 0 ? (
              <p className="muted">{t("start.fixes.none")}</p>
            ) : (
              <ol className="fix-list">
                {report.fixes.map((fix) => (
                  <li key={fix.check_id}>
                    <strong>{t(fix.title_key)}</strong>{" "}
                    <span className={`badge ${fix.severity === "blocker" ? "badge-warning" : "badge-neutral"}`}>
                      {t(`report.severity.${fix.severity}`)}
                    </span>
                    <p>{renderMessage(lang, fix.message_key, fix.params)}</p>
                    {fix.checklist_keys.length > 0 && (
                      <ul className="checklist">
                        {fix.checklist_keys.map((k) => (
                          <li key={k}>{t(k)}</li>
                        ))}
                      </ul>
                    )}
                    {fix.copy_text && (
                      <>
                        <p className="small muted">{t("start.fixes.copy")}</p>
                        <pre className="copy-text">{fix.copy_text.trim()}</pre>
                      </>
                    )}
                    <p className="small muted">
                      {t("start.fixes.blocks", {
                        providers: fix.blocks.map((id) => readiness(id)?.provider_name ?? id).join(", "),
                      })}{" "}
                      <SourceLink url={fix.source_url} />
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </>
        )}
        <p className="muted small honesty">{t("readiness.disclaimer")}</p>
        <p className="muted small">{t("start.fixes.guidance")}</p>
      </div>

      {others.length > 0 && (
        <>
          <h3>{t("start.others")}</h3>
          <ul className="provider-list">
            {others.map((m) => {
              const r = readiness(m.provider_id);
              return (
                <li key={m.provider_id} className="card provider-row">
                  <div className="provider-head">
                    <strong>{m.name}</strong>
                    <StatusBadge match={m} />
                    <RoleBadge rec={rec} match={m} />
                    <span className="fit muted">{t("start.fit", { fit: m.fit ?? 0 })}</span>
                    {m.section === "other_model" && (
                      <span className="badge badge-neutral">{t(`start.other_model.${m.role}`)}</span>
                    )}
                  </div>
                  <p className="small">
                    {isQuoteOnly(m.fee) ? (
                      <span>{t("start.pricing_on_request")}</span>
                    ) : (
                      <>
                        <span className="num">{formatMoney(lang, m.fee.you_keep)}</span>{" "}
                        <span className="muted">/ {formatMoney(lang, m.fee.customer_pays)}</span>
                      </>
                    )}
                    {r && r.items.length > 0 && (
                      <span className="muted"> &middot; {t("readiness.score", { ready: r.ready, total: r.total })}</span>
                    )}
                  </p>
                  <Freshness providerId={m.provider_id} />
                  <details>
                    <summary>{t("start.why")}</summary>
                    <ProviderReasons match={m} />
                  </details>
                  {m.status === "needs_check" && m.verify_url && (
                    <p className="small">
                      <a href={m.verify_url} target="_blank" rel="noreferrer noopener">
                        {t("start.verify")}
                      </a>
                    </p>
                  )}
                  <ConnectPanel match={m} answers={rec.answers} siteUrl={siteUrl} />
                </li>
              );
            })}
          </ul>
        </>
      )}

      {(rec.not_available.length > 0 || rec.excluded.length > 0) && (
        <details className="not-available">
          <summary>{t("start.na", { count: rec.not_available.length + rec.excluded.length })}</summary>
          <ul>
            {rec.not_available.map((m) => (
              <li key={m.provider_id}>
                <strong>{m.name}</strong>:{" "}
                {m.main_reason ? renderMessage(lang, m.main_reason.message_key, m.main_reason.params) : ""}{" "}
                <SourceLink url={m.main_reason?.source_url ?? null} />
              </li>
            ))}
            {rec.excluded.map((x) => (
              <li key={x.provider_id}>
                <strong>{x.name}</strong>: {x.reason} <SourceLink url={x.source} />
              </li>
            ))}
          </ul>
        </details>
      )}

      <div className="results-actions">
        <button className="btn btn-secondary" type="button" onClick={copy}>
          {copied ? t("start.copied") : t("start.copy")}
        </button>
        {hasUrl && (
          <button className="btn btn-secondary" type="button" onClick={onAgain} disabled={scan.phase === "running"}>
            {t("start.scan.again")}
          </button>
        )}
        <button className="btn btn-secondary" type="button" onClick={onRestart}>
          {t("start.restart")}
        </button>
      </div>
      <p className="muted small" role="note">
        {t("report.disclaimer")}
      </p>
      <p className="muted small">{t("start.privacy")}</p>
    </section>
  );
}
