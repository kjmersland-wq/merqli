import { useI18n } from "../i18n/I18nProvider";
import { providerData, type Recommendation, type TaxHandling } from "../match";
import { formatMoney, renderMessage } from "./format";
import { TaxExplainer } from "./TaxExplainer";

interface Props {
  rec: Recommendation;
  onTaxChange: (handling: TaxHandling) => void;
}

function nameOf(id: string): string {
  return providerData.providers.find((p) => p.id === id)?.name ?? id;
}

/** "Our suggestion" when the person was unsure; otherwise a line to go back to the suggestion. */
export function TaxSuggestion({ rec, onTaxChange }: Props) {
  const { lang, t } = useI18n();
  const advice = rec.tax_advice ?? null;
  const handling = rec.answers.tax_handling;

  if (!advice) {
    return (
      <p className="muted small tax-viewing">
        {t("start.suggest.viewing", { choice: t(`match.tax.choice.${handling}`) })}{" "}
        <button type="button" className="btn-link" onClick={() => onTaxChange("unsure")}>
          {t("start.suggest.back")}
        </button>
      </p>
    );
  }
  const other: TaxHandling = advice.recommended === "mor" ? "self" : "mor";
  const example = advice.example;
  const price = example?.mor_fee.customer_pays;
  return (
    <section className="card tax-suggestion" aria-labelledby="tax-suggest-title">
      <h3 id="tax-suggest-title">{t("start.suggest.title")}</h3>
      <p>
        <strong>
          {t("start.suggest.line", { model: renderMessage(lang, `match.tax.model.${advice.recommended}`) })}
        </strong>{" "}
        <span className="muted">
          {t("start.suggest.confidence", { confidence: t(`match.tax.confidence.${advice.confidence}`) })}
        </span>
      </p>
      <ul>
        {advice.reasons.map((r, i) => (
          <li key={`${r.code}-${i}`}>
            {renderMessage(lang, r.message_key, r.params)}
            {r.source_url && (
              <>
                {" "}
                <a href={r.source_url} target="_blank" rel="noreferrer noopener">
                  {t("start.source")}
                </a>
              </>
            )}
          </li>
        ))}
      </ul>
      {example && price && (
        <details>
          <summary>{t("start.suggest.example")}</summary>
          <ul className="small">
            <li>
              {renderMessage(lang, "match.tax.example.mor", {
                provider: nameOf(example.mor_provider_id),
                fee: formatMoney(lang, example.mor_fee.provider_fee),
                price: formatMoney(lang, price),
              })}
            </li>
            <li>
              {renderMessage(lang, "match.tax.example.processor", {
                provider: nameOf(example.processor_provider_id),
                fee: formatMoney(lang, example.processor_fee.provider_fee),
                price: formatMoney(lang, price),
              })}
            </li>
            {example.approximate && <li className="muted">{t("match.tax.example.approximate")}</li>}
            {example.yearly_gap && example.sales_per_month !== null && example.gap_direction && (
              <li>
                {renderMessage(
                  lang,
                  example.gap_direction === "mor_costs_more"
                    ? "match.tax.example.gap_more"
                    : "match.tax.example.gap_less",
                  { sales: String(example.sales_per_month), gap: formatMoney(lang, example.yearly_gap) },
                )}
              </li>
            )}
          </ul>
        </details>
      )}
      <p>
        <button type="button" className="btn btn-secondary" onClick={() => onTaxChange(other)}>
          {t("start.suggest.switch")}
        </button>
      </p>
      <details>
        <summary>{t("start.tax.explain.link")}</summary>
        <TaxExplainer />
      </details>
    </section>
  );
}
