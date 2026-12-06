import { Link } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";

const FEATURES = ["sdk", "mor", "limits"] as const;

export function Home() {
  const { lang, t } = useI18n();
  return (
    <>
      <section className="hero">
        <span className="eyebrow">{t("home.eyebrow")}</span>
        <h1>{t("home.title")}</h1>
        <p className="lead">{t("home.lead")}</p>
        <div className="cta-row">
          <Link className="btn btn-primary" to={`/${lang}/start`}>
            {t("home.cta.primary")}
          </Link>
          <Link className="btn btn-secondary" to={`/${lang}/pricing`}>
            {t("home.cta.secondary")}
          </Link>
        </div>
      </section>
      <section className="grid-3">
        {FEATURES.map((f) => (
          <article className="card" key={f}>
            <h3>{t(`home.feature.${f}.title`)}</h3>
            <p className="muted">{t(`home.feature.${f}.body`)}</p>
          </article>
        ))}
      </section>
    </>
  );
}
