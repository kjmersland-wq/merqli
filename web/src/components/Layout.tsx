import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";
import { LANGS } from "../i18n/config";
import { useTheme, type Theme } from "../theme";

const THEMES: Theme[] = ["light", "system", "dark"];

export function Layout() {
  const { lang, t } = useI18n();
  const [theme, setTheme] = useTheme();
  const { pathname, search, hash } = useLocation();

  // Swap only the leading language segment so the user stays on the same page.
  const rest = pathname.replace(/^\/[^/]+/, "");
  const switchTo = (code: string) => `/${code}${rest}${search}${hash}`;

  return (
    <div className="page">
      <a className="skip-link" href="#main">
        {t("a11y.skip")}
      </a>
      <header className="site-header">
        <div className="container">
          <Link className="brand" to={`/${lang}`}>
            <span className="brand-mark" aria-hidden="true">
              M
            </span>
            {t("app.name")}
          </Link>
          <nav className="nav" aria-label={t("nav.menu")}>
            <NavLink to={`/${lang}`} end>
              {t("nav.home")}
            </NavLink>
            <NavLink to={`/${lang}/pricing`}>{t("nav.pricing")}</NavLink>
            <NavLink to={`/${lang}/docs`}>{t("nav.docs")}</NavLink>
            <NavLink to={`/${lang}/design`}>{t("nav.design")}</NavLink>
            <NavLink to={`/${lang}/app/signin`}>{t("nav.signin")}</NavLink>
          </nav>
          <div className="controls">
            <div className="segmented" role="group" aria-label={t("lang.label")}>
              {LANGS.map((code) => (
                <Link
                  key={code}
                  to={switchTo(code)}
                  hrefLang={code}
                  lang={code}
                  aria-current={code === lang ? "true" : undefined}
                >
                  {code.toUpperCase()}
                </Link>
              ))}
            </div>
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
        </div>
      </main>
      <footer className="site-footer">
        <div className="container">
          <p>{t("footer.disclaimer")}</p>
          <p>{t("footer.notpayment")}</p>
        </div>
      </footer>
    </div>
  );
}
