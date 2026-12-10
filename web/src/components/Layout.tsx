import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { FEATURES } from "../config";
import { useI18n } from "../i18n/I18nProvider";
import { LanguageSuggestion } from "./LanguageSuggestion";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { ShareRow } from "./ShareRow";
import { useSeo } from "../seo-client";
import { useTheme, type Theme } from "../theme";

const THEMES: Theme[] = ["light", "system", "dark"];

export function Layout() {
  const { lang, t, path } = useI18n();
  const [theme, setTheme] = useTheme();
  const { pathname } = useLocation();
  useSeo(lang, pathname);

  return (
    <div className="page">
      <a className="skip-link" href="#main">
        {t("a11y.skip")}
      </a>
      <header className="site-header">
        <div className="container">
          <Link className="brand" to={path("/")} aria-label={t("app.name")}>
            <img className="logo logo-light" src="/logo-horizontal.svg" width="108" height="32" alt="" />
            <img
              className="logo logo-dark"
              src="/logo-horizontal-on-dark.svg"
              width="108"
              height="32"
              alt=""
            />
            <img className="logo logo-icon" src="/icon-square.svg" width="32" height="32" alt="" />
          </Link>
          <nav className="nav" aria-label={t("nav.menu")}>
            <NavLink to={path("/")} end>
              {t("nav.home")}
            </NavLink>
            <NavLink to={path("/pricing")}>{t("nav.pricing")}</NavLink>
            <NavLink to={path("/docs")}>{t("nav.docs")}</NavLink>
            <NavLink to={path("/guide")}>{t("nav.guide")}</NavLink>
            {FEATURES.auth && <NavLink to={path("/app/signin")}>{t("nav.signin")}</NavLink>}
          </nav>
          <div className="controls">
            <LanguageSwitcher />
            <div className="segmented" role="group" aria-label={t("theme.label")}>
              {THEMES.map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={theme === value}
                  onClick={() => setTheme(value)}
                >
                  {t(`theme.${value}`)}
                </button>
              ))}
            </div>
          </div>
        </div>
      </header>
      <main id="main">
        <div className="container">
          <Outlet />
          <ShareRow />
        </div>
      </main>
      <footer className="site-footer">
        <div className="container">
          <p>{t("footer.disclaimer")}</p>
          <p>{t("footer.notpayment")}</p>
          <div className="footer-meta">
            {/* Year comes from the current date, never hard-coded. */}
            <p suppressHydrationWarning>{t("footer.copyright", { year: new Date().getFullYear() })}</p>
            <nav aria-label={t("footer.links")}>
              <Link to={path("/legal")}>{t("footer.legal")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={path("/privacy")}>{t("footer.privacy")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={path("/terms")}>{t("footer.terms")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={path("/refund")}>{t("footer.refund")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={path("/contact")}>{t("footer.contact")}</Link>
            </nav>
          </div>
        </div>
      </footer>
      <LanguageSuggestion />
    </div>
  );
}
