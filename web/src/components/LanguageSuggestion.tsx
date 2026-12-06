import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { LOCALES } from "../i18n/config";
import { useI18n } from "../i18n/I18nProvider";
import { LANG_META, localePath, stripLang, type Lang } from "../i18n/locales.ts";
import { detectBrowserLang, readStoredLang, rememberLang } from "../i18n/preference";

/**
 * A dismissible hint, never a redirect. Decided after mount so the prerendered HTML and the first
 * client render are identical. Its text comes from the suggested language's own catalog.
 */
export function LanguageSuggestion() {
  const { lang } = useI18n();
  const { pathname, search, hash } = useLocation();
  const [preferred, setPreferred] = useState<Lang | null>(null);

  useEffect(() => {
    const p = readStoredLang() ?? detectBrowserLang();
    setPreferred(p && p !== lang ? p : null);
  }, [lang]);

  useEffect(() => {
    if (!preferred) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") dismiss();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preferred]);

  function dismiss() {
    rememberLang(lang);
    setPreferred(null);
  }

  if (!preferred) return null;
  const m = LOCALES[preferred];
  const href = `${localePath(preferred, stripLang(pathname))}${search}${hash}`;
  return (
    <div
      className="lang-suggest"
      role="region"
      aria-label={m["lang.suggest.region"]}
      lang={LANG_META[preferred].htmlLang}
    >
      <p>{m["lang.suggest.text"]}</p>
      <Link className="btn btn-primary" to={href} onClick={() => rememberLang(preferred)}>
        {m["lang.suggest.action"]}
      </Link>
      <button type="button" className="btn btn-secondary" onClick={dismiss}>
        {m["lang.suggest.dismiss"]}
      </button>
    </div>
  );
}
