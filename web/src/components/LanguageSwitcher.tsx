import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";
import { LANG_IDS, LANG_META, localePath, stripLang, type Lang } from "../i18n/locales.ts";
import { rememberLang } from "../i18n/preference";

/** Dropdown built on <details>: works before hydration and without JS; every option is a real link. */
export function LanguageSwitcher() {
  const { lang, t } = useI18n();
  const { pathname, search, hash } = useLocation();
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const closeIfOutside = (e: Event) => {
      if (el.open && !el.contains(e.target as Node)) el.open = false;
    };
    const onKey = (e: KeyboardEvent) => {
      if (!el.open) return;
      if (e.key === "Escape") {
        el.open = false;
        el.querySelector("summary")?.focus();
      }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const items = [...el.querySelectorAll<HTMLAnchorElement>("a")];
        const i = items.indexOf(document.activeElement as HTMLAnchorElement);
        const next = e.key === "ArrowDown" ? (i + 1) % items.length : i <= 0 ? items.length - 1 : i - 1;
        items[next]?.focus();
        e.preventDefault();
      }
    };
    document.addEventListener("pointerdown", closeIfOutside);
    document.addEventListener("focusin", closeIfOutside);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", closeIfOutside);
      document.removeEventListener("focusin", closeIfOutside);
      document.removeEventListener("keydown", onKey);
    };
  }, []);
  useEffect(() => {
    if (ref.current) ref.current.open = false;
  }, [pathname]);

  const rest = stripLang(pathname);
  const target = (code: Lang) => `${localePath(code, rest)}${search}${hash}`;
  const current = LANG_META[lang];
  return (
    <details className="lang-switch" ref={ref}>
      {/* The visible text (the native name) is part of the accessible name (WCAG 2.5.3). */}
      <summary aria-label={t("lang.button.aria", { language: current.native })}>
        <span className="lang-code" aria-hidden="true">
          {lang.toUpperCase()}
        </span>
        <span className="lang-name">{current.native}</span>
        <svg className="lang-chevron" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
          <path d="M2 4l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </svg>
      </summary>
      <ul className="lang-list" aria-label={t("lang.list.aria")}>
        {LANG_IDS.map((code) => (
          <li key={code}>
            <Link
              to={target(code)}
              lang={LANG_META[code].htmlLang}
              hrefLang={LANG_META[code].hreflang}
              aria-current={code === lang ? "true" : undefined}
              onClick={() => rememberLang(code)}
            >
              <span className="lang-code" aria-hidden="true">
                {code.toUpperCase()}
              </span>
              <span>{t(`lang.${code}`)}</span>
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}
