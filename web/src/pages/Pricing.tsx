import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { useI18n } from "../i18n/I18nProvider";

/** Only plans that config/pricing.json marks "available" are shown. Today that is Free alone. */
const PLANS = (Object.keys(pricing.plans) as (keyof typeof pricing.plans)[]).filter(
  (id) => pricing.plans[id].status === "available",
);

/** Plan copy comes from locales/. */
export function Pricing() {
  const { t } = useI18n();

  // Same order as the provider data file, no favourite.
  const names = GUIDE_PROVIDERS.map((id) => providerData.providers.find((p) => p.id === id)?.name ?? id).join(", ");

  return (
    <>
      <div className="page-head">
        <h1>{t("pricing.title")}</h1>
        <p className="lead">{t("pricing.lead")}</p>
      </div>
      <div className="grid-3">
        {PLANS.map((id) => (
          <article className="card" key={id}>
            <h2>{t(`pricing.plan.${id}.name`)}</h2>
            <p className="price">
              <strong>{t("pricing.price.free")}</strong>
            </p>
            <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
          </article>
        ))}
      </div>
      <p className="muted small">{t("pricing.works_with", { providers: names })}</p>
      <p className="muted">{t("pricing.note.keys")}</p>
    </>
  );
}
