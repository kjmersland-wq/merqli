import { useI18n } from "../i18n/I18nProvider";

/** Placeholder page for Docs, Privacy and Terms until their milestones. */
export function Stub({ name }: { name: "docs" | "privacy" | "terms" }) {
  const { t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t(`${name}.title`)}</h1>
        <p className="lead">{t(`${name}.lead`)}</p>
      </div>
      <div className="card narrow">
        <p className="muted">{t(`${name}.stub`)}</p>
      </div>
    </>
  );
}
