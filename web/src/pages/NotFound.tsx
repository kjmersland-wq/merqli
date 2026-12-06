import { Link } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";

export function NotFound() {
  const { lang, t } = useI18n();
  return (
    <div className="page-head">
      <h1>{t("notfound.title")}</h1>
      <Link className="btn btn-secondary" to={`/${lang}`}>
        {t("notfound.back")}
      </Link>
    </div>
  );
}
