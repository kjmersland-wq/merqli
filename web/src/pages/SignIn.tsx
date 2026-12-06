import { useI18n } from "../i18n/I18nProvider";

/** Sign-in stub. No auth yet: the form is disabled and sends nothing. */
export function SignIn() {
  const { t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t("signin.title")}</h1>
        <p className="lead">{t("signin.lead")}</p>
      </div>
      <form className="card narrow" onSubmit={(e) => e.preventDefault()}>
        <div className="field">
          <label htmlFor="email">{t("signin.email")}</label>
          <input id="email" className="input" type="email" autoComplete="email" disabled />
        </div>
        <button className="btn btn-primary" type="submit" disabled>
          {t("signin.submit")}
        </button>
        <p className="muted" style={{ marginTop: "var(--space-4)" }}>
          {t("signin.stub")}
        </p>
      </form>
    </>
  );
}
