import { useI18n } from "../i18n/I18nProvider";

const SECTIONS = ["operator", "contact", "status", "payments"] as const;

/** Legal notice. Draft: clearly marked, pending review. All copy lives in locales/. */
export function Legal() {
  const { t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t("legal.title")}</h1>
      </div>
      <p className="notice" role="note">
        {t("legal.draft")}
      </p>
      <div className="card narrow legal">
        {SECTIONS.map((name) => (
          <section key={name}>
            <h2>{t(`legal.${name}.heading`)}</h2>
            <p>{t(`legal.${name}.body`)}</p>
          </section>
        ))}
      </div>
    </>
  );
}
