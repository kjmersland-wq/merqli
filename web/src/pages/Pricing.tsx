import { providerData } from "../match";
import pricing from "../../../config/pricing.json";
import { Rich } from "../components/Rich";
import { GUIDE_PROVIDERS } from "../guide/providers";
import { useI18n } from "../i18n/I18nProvider";

const PLANS = ["free", "pro", "monitor"] as const;

/**
 * Plan copy comes from locales/. A plan is shown with a price only when config/pricing.json marks
 * it "available". Plans that are "coming_soon" show no price and no buy button, only a waitlist link.
 */
export function Pricing() {
  const { lang, t } = useI18n();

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
          const soon = pricing.plans[id].status === "coming_soon";
          return (
            <article className="card" key={id}>
              <h2>{t(`pricing.plan.${id}.name`)}</h2>
              <p className="price">
                <strong>{soon ? t("pricing.soon") : t("pricing.price.free")}</strong>
              </p>
              <p className="muted">{t(`pricing.plan.${id}.desc`)}</p>
              {soon && (
                <p>
                  <Rich text={t(`pricing.waitlist.${id === "pro" ? "pro" : "monitor"}`)} lang={lang} />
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
