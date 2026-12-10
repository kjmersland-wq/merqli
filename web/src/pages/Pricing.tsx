import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { useI18n } from "../i18n/I18nProvider";
import { LANG_META } from "../i18n/locales";

const PLANS = ["free", "pro", "monitor"] as const;
const TYPE = { pro: "pricing.type.once", monitor: "pricing.type.subscription" } as const;
const SUFFIX = { free: null, pro: "pricing.price.once", monitor: "pricing.price.month" } as const;

/**
 * Plan copy comes from locales/; prices and the Polar checkout links come from config/pricing.json,
 * the single source of truth (`plans.<id>.checkout_url`, one value per paid plan).
 * TODO(polar): paste the Polar checkout link for Pro into config/pricing.json. Empty = button disabled.
 * Monitor is not built, so `purchasable` is false and it has no checkout link at all.
 * A plan is shown only when its status is "available".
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

  return (
    <>
      <div className="page-head">
        <h1>{t("pricing.title")}</h1>
        <p className="lead">{t("pricing.lead")}</p>
      </div>
      <div className="grid-3">
        {PLANS.map((id) => {
          const plan = pricing.plans[id];
          if (plan.status !== "available") return null;
          const suffix = SUFFIX[id];
          const checkoutUrl = id === "pro" ? pricing.plans.pro.checkout_url : "";
          return (
            <article className="card" key={id}>
              <h2>{t(`pricing.plan.${id}.name`)}</h2>
              <p className="price">
                <strong>{plan.amount_minor === 0 ? t("pricing.price.free") : money(plan.amount_minor)}</strong>
                {suffix && <span className="muted"> {t(suffix)}</span>}
              </p>
              {id !== "free" && <p className="muted small">{t(TYPE[id])}</p>}
              <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
              {id === "pro" && (
                <p className="small">
                  <strong>{t("pricing.delivery.label")}.</strong> {t("pricing.plan.pro.delivery")}
                </p>
              )}
              {id === "pro" &&
                (checkoutUrl ? (
                  <a className="btn btn-primary" href={checkoutUrl} rel="noopener">
                    {t("pricing.buy.pro")}
                  </a>
                ) : (
                  <button className="btn btn-primary" type="button" disabled>
                    {t("pricing.buy.pro")}
                  </button>
                ))}
              {id === "monitor" && <p className="muted small">{t("pricing.monitor.soon")}</p>}
            </article>
          );
        })}
      </div>
      <p className="muted small">{t("pricing.works_with", { providers: names })}</p>
      <p className="muted">{t("pricing.note.keys")}</p>
      <p className="muted">{t("pricing.note.mor")}</p>
      {!pricing.plans.pro.checkout_url && (
        <p className="muted">{t("pricing.checkout.pending")}</p>
      )}
    </>
  );
}
