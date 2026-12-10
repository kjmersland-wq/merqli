import { Link } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";
import { FAQ_COUNT } from "../seo";

const FEATURES = ["sdk", "mor", "limits"] as const;
/** The path through the site: check fit, follow a guide, pick a plan. */
const STEPS = [
  { id: "start", to: "/start" },
  { id: "guide", to: "/guide" },
  { id: "pricing", to: "/pricing" },
] as const;
const FAQ = Array.from({ length: FAQ_COUNT }, (_, i) => i + 1);

export function Home() {
  const { t, path } = useI18n();
  return (
    <>
      <section className="hero">
        <span className="eyebrow">{t("home.eyebrow")}</span>
        <h1>{t("home.title")}</h1>
        <p className="lead">{t("home.lead")}</p>
        <div className="cta-row">
          <Link className="btn btn-primary" to={path("/start")}>
            {t("home.cta.primary")}
          </Link>
          <Link className="btn btn-secondary" to={path("/pricing")}>
            {t("home.cta.secondary")}
          </Link>
        </div>
      </section>
      <section className="grid-3">
        {FEATURES.map((f) => (
          <article className="card" key={f}>
            <h2>{t(`home.feature.${f}.title`)}</h2>
            <p className="muted">{t(`home.feature.${f}.body`)}</p>
          </article>
        ))}
      </section>
      <section aria-labelledby="home-steps">
        <h2 id="home-steps">{t("home.steps.title")}</h2>
        <ol className="grid-3">
          {STEPS.map((step) => (
            <li className="card" key={step.id}>
              <h3>
                <Link to={path(step.to)}>{t(`home.steps.${step.id}.link`)}</Link>
              </h3>
              <p className="muted">{t(`home.steps.${step.id}.body`)}</p>
            </li>
          ))}
        </ol>
      </section>
      <section aria-labelledby="home-faq">
        <h2 id="home-faq">{t("home.faq.title")}</h2>
        {FAQ.map((n) => (
          <div key={n}>
            <h3>{t(`home.faq.${n}.q`)}</h3>
            <p className="muted">{t(`home.faq.${n}.a`)}</p>
          </div>
        ))}
      </section>
    </>
  );
}
