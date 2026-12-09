import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { Rich } from "../components/Rich";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { useI18n } from "../i18n/I18nProvider";
import { LANG_META } from "../i18n/locales";

const PLANS = ["free", "pro", "monitor"] as const;
const TYPE = { pro: "pricing.type.once", monitor: "pricing.type.subscription" } as const;
const SUFFIX = { free: null, pro: "pricing.price.once", monitor: "pricing.price.month" } as const;

/**
 * Plan copy comes from locales/; prices and the Dodo checkout links come from config/pricing.json,
 * the single source of truth (`plans.<id>.checkout_url`, one value per paid plan).
 * A plan is for sale only when its status is "available".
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
          // Empty = not set yet, so the button stays disabled.
          const checkoutUrl = id === "free" ? "" : pricing.plans[id].checkout_url;
          return (
            <article className="card" key={id}>
              <h2>{t(`pricing.plan.${id}.name`)}</h2>
              <p className="price">
                <strong>{plan.amount_minor === 0 ? t("pricing.price.free") : money(plan.amount_minor)}</strong>
                {suffix && <span className="muted"> {t(suffix)}</span>}
              </p>
              {id !== "free" && <p className="muted small">{t(TYPE[id])}</p>}
              <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
              {id !== "free" && (
                <>
                  <p className="small">
                    <strong>{t("pricing.delivery.label")}.</strong> {t(`pricing.plan.${id}.delivery`)}
                  </p>
                  <p className="muted small">
                    {t("pricing.product_id")}: <code>{pricing.plans[id].dodo_product_id}</code>
                  </p>
                </>
              )}
              {id !== "free" &&
                (checkoutUrl ? (
                  <a className="btn btn-primary" href={checkoutUrl} rel="noopener">
                    {t(`pricing.buy.${id}`)}
                  </a>
                ) : (
                  <button className="btn btn-primary" type="button" disabled>
                    {t(`pricing.buy.${id}`)}
                  </button>
                ))}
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
