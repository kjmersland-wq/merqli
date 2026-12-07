import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { Rich } from "../components/Rich";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { useI18n } from "../i18n/I18nProvider";
import { LANG_META } from "../i18n/locales";

const PLANS = ["free", "pro", "monitor"] as const;
const SUFFIX = { free: null, pro: "pricing.price.once", monitor: null } as const;

/**
 * Plan copy comes from locales/; prices and the Pro checkout link come from config/pricing.json,
 * the single source of truth. A plan is for sale only when its status is "available".
 * Monitor is "coming_soon": no price, no buy button, only a waitlist link.
 */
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
  // The one place the Dodo checkout link is read. Empty = not set yet, so the button stays disabled.
  const checkoutUrl = pricing.plans.pro.checkout_url;

  return (
    <>
      <div className="page-head">
        <h1>{t("pricing.title")}</h1>
        <p className="lead">{t("pricing.lead")}</p>
      </div>
      <div className="grid-3">
        {PLANS.map((id) => {
          const plan = pricing.plans[id];
          const forSale = plan.status === "available";
          const suffix = SUFFIX[id];
          return (
            <article className="card" key={id}>
              <h2>{t(`pricing.plan.${id}.name`)}</h2>
              <p className="price">
                <strong>
                  {!forSale ? t("pricing.soon") : plan.amount_minor === 0 ? t("pricing.price.free") : money(plan.amount_minor)}
                </strong>
                {forSale && suffix && <span className="muted"> {t(suffix)}</span>}
              </p>
              <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
              {id === "pro" && forSale &&
                (checkoutUrl ? (
                  <a className="btn btn-primary" href={checkoutUrl} rel="noopener">
                    {t("pricing.buy.pro")}
                  </a>
                ) : (
                  <button className="btn btn-primary" type="button" disabled>
                    {t("pricing.buy.pro")}
                  </button>
                ))}
              {id === "monitor" && !forSale && (
                <p>
                  <Rich text={t("pricing.waitlist.monitor")} lang={lang} />
                </p>
              )}
            </article>
          );
        })}
      </div>
      <p className="muted">{t("pricing.note.vat")}</p>
      <p className="muted small">{t("pricing.works_with", { providers: names })}</p>
      <p style={{ marginTop: "var(--space-5)" }}>
        <Rich text={t("pricing.accept")} lang={lang} />
      </p>
      <p className="muted">{t("pricing.note.keys")}</p>
      <p className="muted">{t("pricing.note.mor")}</p>
    </>
  );
}
