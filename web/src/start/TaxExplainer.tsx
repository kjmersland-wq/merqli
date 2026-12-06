import { useI18n } from "../i18n/I18nProvider";
import { providerData } from "../match";

const ROWS = ["seller", "files", "refunds", "fee", "payout", "flex", "switch"] as const;

function Receipt({ seller, label }: { seller: string; label: string }) {
  return (
    <svg viewBox="0 0 120 92" width="120" height="92" aria-hidden="true" focusable="false" className="receipt">
      <path
        d="M8 4h104v80l-8-5-8 5-8-5-8 5-8-5-8 5-8-5-8 5-8-5-8 5-8-5-8 5z"
        fill="var(--surface)"
        stroke="var(--border)"
        strokeWidth="1.5"
      />
      <text x="16" y="24" fontSize="9" fill="var(--text-muted)">
        {label}
      </text>
      <text x="16" y="40" fontSize="12" fontWeight="600" fill="var(--text)">
        {seller}
      </text>
      <line x1="16" y1="52" x2="104" y2="52" stroke="var(--border)" />
      <line x1="16" y1="62" x2="84" y2="62" stroke="var(--border)" />
      <line x1="16" y1="72" x2="96" y2="72" stroke="var(--border)" />
    </svg>
  );
}

/** Shared by the /start form and the results. Facts come from the checked provider data. */
export function TaxExplainer() {
  const { lang, t } = useI18n();
  const withPayout = providerData.providers.filter((p) => p.payout);
  return (
    <div className="tax-explainer">
      <h3>{t("start.tax.explain.title")}</h3>
      <p>{t("start.tax.explain.intro")}</p>
      <div className="tax-receipts" role="img" aria-label={t("start.tax.receipts.alt")}>
        <Receipt seller={t("start.tax.receipt.provider")} label={t("start.tax.receipt.seller")} />
        <Receipt seller={t("start.tax.receipt.you")} label={t("start.tax.receipt.seller")} />
      </div>
      <table className="tax-compare">
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">{t("start.q.tax")}</span>
            </th>
            <th scope="col">{t("start.tax.col.mor")}</th>
            <th scope="col">{t("start.tax.col.self")}</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map((row) => (
            <tr key={row}>
              <th scope="row">{t(`start.tax.row.${row}`)}</th>
              {row === "payout" ? (
                <td colSpan={2}>
                  {t("start.tax.row.payout.none")}
                  <ul className="small">
                    {withPayout.map((p) => (
                      <li key={p.id}>
                        {t("start.tax.payout_example", {
                          provider: p.name,
                          summary: p.payout?.summary[lang] ?? p.payout?.summary.en ?? "",
                        })}{" "}
                        <a href={p.payout?.source} target="_blank" rel="noreferrer noopener">
                          {t("start.source")}
                        </a>
                      </li>
                    ))}
                  </ul>
                </td>
              ) : (
                <>
                  <td>{t(`start.tax.row.${row}.mor`)}</td>
                  <td>{t(`start.tax.row.${row}.self`)}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        <strong>{t("start.tax.links")}</strong>
      </p>
      <ul className="small">
        {Object.entries(providerData.tax_context).map(([key, fact]) => (
          <li key={key}>
            <a href={fact.source} target="_blank" rel="noreferrer noopener">
              {t(`start.tax.link.${key}`)}
            </a>
            : {fact.summary[lang] ?? fact.summary.en}
          </li>
        ))}
      </ul>
      <p className="muted small">{t("footer.disclaimer")}</p>
    </div>
  );
}
