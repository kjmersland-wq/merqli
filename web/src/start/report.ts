// Markdown for "Copy report". Mirrors merqli.core.check.report_markdown in structure; it is built
// in the browser from the same data, so nothing is sent anywhere to produce it.

import type { Lang } from "../i18n/config";
import { localePath } from "../i18n/locales.ts";
import { SITE } from "../seo.ts";
import type { Recommendation } from "../match";
import { isGuideProvider } from "../guide/providers";
import { formatDate, formatMoney, renderMessage } from "./format";
import type { CheckReport } from "./types";

export function reportMarkdown(lang: Lang, rec: Recommendation, report: CheckReport | null): string {
  const t = (key: string, params?: Record<string, string>) => renderMessage(lang, key, params);
  const out: string[] = [`# ${t("report.title")}`, ""];
  out.push(`_${t("report.rules_checked", { date: formatDate(lang, rec.verified_at) })}_`, "");

  const best = rec.main.find((m) => m.provider_id === rec.best);
  out.push(t("report.tax_choice", { choice: t(`match.tax.choice.${rec.answers.tax_handling}`) }), "");
  const advice = rec.tax_advice;
  if (advice) {
    out.push(
      t("report.tax_suggestion", {
        model: t(`match.tax.model.${advice.recommended}`),
        confidence: t(`match.tax.confidence.${advice.confidence}`),
      }),
    );
    for (const r of advice.reasons) out.push(`- ${t(r.message_key, r.params)}`);
    out.push("");
  }
  if (!best) {
    out.push(`**${t("report.no_best")}**`, "");
  } else {
    out.push(`## ${t("report.best", { provider: best.name })}`);
    for (const r of best.reasons) {
      out.push(`- ${t(r.message_key, r.params)}${r.source_url ? ` (${r.source_url})` : ""}`);
    }
    out.push("");
  }
  const others = [...rec.main, ...rec.other_model].filter((m) => m.provider_id !== rec.best);
  if (others.length) {
    out.push(`## ${t("report.others")}`, "");
    for (const m of others) {
      out.push(`- **${m.name}** (${t(`match.status.${m.status}`)}) - ${m.fit}/100`);
      if (m.status === "needs_check" && m.verify_url) {
        out.push(`  - ${t("report.verify")}: ${m.verify_url}`);
      }
    }
    out.push("");
  }
  if (rec.not_available.length || rec.excluded.length) {
    out.push(`## ${t("report.not_available")}`, "");
    for (const m of rec.not_available) {
      const why = m.main_reason ? t(m.main_reason.message_key, m.main_reason.params) : "";
      out.push(`- **${m.name}**: ${why}`);
    }
    for (const x of rec.excluded) out.push(`- **${x.name}**: ${x.reason} (${x.source})`);
    out.push("");
  }
  if (report?.scan && !report.scan.error) {
    out.push(`## ${t("report.readiness")}`, "");
    for (const r of report.readiness) {
      out.push(`### ${r.provider_name}: ${t("readiness.score", { ready: String(r.ready), total: String(r.total) })}`);
      for (const item of r.items) {
        const check = item.checks[0];
        const title = check ? t(`scan.check.${check.id}.title`) : t(`readiness.manual.${item.requirement}.title`);
        const detail = check ? t(check.message_key, check.params) : t(item.message_key ?? "readiness.no_check");
        out.push(`- [${t(`readiness.status.${item.status}`)}] **${title}**: ${detail}`);
      }
      if (r.source_url) out.push(`- ${t("report.provider_rules")}: ${r.source_url}`);
      out.push("");
    }
    out.push(`_${t("readiness.disclaimer")}_`, "");
  }
  if (report?.fixes.length) {
    out.push(`## ${t("report.fixes")}`, "");
    report.fixes.forEach((fix, i) => {
      out.push(`${i + 1}. **${t(fix.title_key)}** (${t(`report.severity.${fix.severity}`)})`);
      out.push(`   ${t(fix.message_key, fix.params)}`);
      for (const key of fix.checklist_keys) out.push(`   - [ ] ${t(key)}`);
      if (fix.copy_text) out.push("", `   > ${fix.copy_text.trim().replace(/\n/g, "\n   > ")}`, "");
      if (fix.source_url) out.push(`   ${t("report.provider_rules")}: ${fix.source_url}`);
    });
    out.push("");
  }
  if (best) {
    out.push(`## ${t("report.next")}`, "", `\`merqli connect ${best.provider_id}\``, "");
    if (isGuideProvider(best.provider_id)) {
      out.push(t("report.guide", { url: `${SITE}${localePath(lang, `/guide/${best.provider_id}`)}` }), "");
    }
  }
  out.push("---", t("report.disclaimer"), "");
  return out.join("\n");
}

export { formatMoney };
