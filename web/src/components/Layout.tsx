import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { FEATURES } from "../config";
import { useI18n } from "../i18n/I18nProvider";
import { LANGS } from "../i18n/config";
import { useSeo } from "../seo-client";
import { useTheme, type Theme } from "../theme";

const THEMES: Theme[] = ["light", "system", "dark"];

export function Layout({ unknownLang = false }: { unknownLang?: boolean }) {
  const { lang, t } = useI18n();
  const [theme, setTheme] = useTheme();
  const { pathname, search, hash } = useLocation();
  useSeo(lang, pathname, unknownLang);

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
          <Link className="brand" to={`/${lang}`} aria-label={t("app.name")}>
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
            <NavLink to={`/${lang}`} end>
              {t("nav.home")}
            </NavLink>
            <NavLink to={`/${lang}/pricing`}>{t("nav.pricing")}</NavLink>
            <NavLink to={`/${lang}/docs`}>{t("nav.docs")}</NavLink>
            <NavLink to={`/${lang}/guide`}>{t("nav.guide")}</NavLink>
            {FEATURES.auth && <NavLink to={`/${lang}/app/signin`}>{t("nav.signin")}</NavLink>}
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
          <div className="footer-meta">
            {/* Year comes from the current date, never hard-coded. */}
            <p suppressHydrationWarning>{t("footer.copyright", { year: new Date().getFullYear() })}</p>
            <nav aria-label={t("footer.links")}>
              <Link to={`/${lang}/legal`}>{t("footer.legal")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={`/${lang}/privacy`}>{t("footer.privacy")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={`/${lang}/terms`}>{t("footer.terms")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={`/${lang}/refund`}>{t("footer.refund")}</Link>
              <span aria-hidden="true"> · </span>
              <Link to={`/${lang}/contact`}>{t("footer.contact")}</Link>
            </nav>
          </div>
        </div>
      </footer>
    </div>
  );
}
