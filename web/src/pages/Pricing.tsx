import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { Rich } from "../components/Rich";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { LANG_META } from "../i18n/locales.ts";
import { useI18n } from "../i18n/I18nProvider";

const PLANS = ["free", "pro", "monitor"] as const;
const SUFFIX = { free: null, pro: "pricing.price.once", monitor: "pricing.price.month" } as const;

/** Plan copy comes from locales/; prices come from config/pricing.json (single source of truth). */
export function Pricing() {
  const { lang, t } = useI18n();
  const money = (minor: number) =>
    new Intl.NumberFormat(LANG_META[lang].intl, {
      style: "currency",
      currency: pricing.currency.toUpperCase(),
      minimumFractionDigits: 0,
    }).format(minor / 100);

  // Same order as the provider data file, no favourite.
  const names = GUIDE_PROVIDERS.map((id) => providerData.providers.find((p) => p.id === id)?.name ?? id).join(", ");

  return (
    <>
      <div className="page-head">
        <h1>{t("pricing.title")}</h1>
        <p className="lead">{t("pricing.lead")}</p>
      </div>
      <div className="grid-3">
        {PLANS.map((id) => {
          const amount = pricing.plans[id].amount_minor;
          const suffix = SUFFIX[id];
          return (
            <article className="card" key={id}>
              <h2>{t(`pricing.plan.${id}.name`)}</h2>
              <p className="price">
                <strong>{amount === 0 ? t("pricing.price.free") : money(amount)}</strong>
                {suffix && <span className="muted"> {t(suffix)}</span>}
              </p>
              <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
            </article>
          );
        })}
      </div>
      <p className="muted">{t("pricing.note.vat")}</p>
      <p className="muted small">
        {t("pricing.works_with", { providers: names })}
      </p>
      {/* Shown with the prices, before anyone buys. Checkout links go next to it when they exist. */}
      <p style={{ marginTop: "var(--space-5)" }}>
        <Rich text={t("pricing.accept")} lang={lang} />
      </p>
      <p className="muted">
        {t("pricing.note.keys")}
      </p>
      <p className="muted">{t("pricing.note.mor")}</p>
    </>
  );
}
