import { lazy } from "react";
import { Link, Navigate, Route, Routes, useParams } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DEFAULT_LANG, isLang } from "./i18n/config";
import { I18nProvider, useI18n } from "./i18n/I18nProvider";
import { Home } from "./pages/Home";
import { Legal } from "./pages/Legal";
import { SignIn } from "./pages/SignIn";
import { Pricing } from "./pages/Pricing";
import { Start } from "./pages/Start";
import { Stub } from "./pages/Stub";

// Dev-only style guide. In production builds the route and the module are removed.
const Design = import.meta.env.DEV
  ? lazy(() => import("./pages/Design").then((m) => ({ default: m.Design })))
  : () => null;

function NotFound() {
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

function LangRoutes() {
  const { lang } = useParams();
  if (!isLang(lang)) return <Navigate to={`/${DEFAULT_LANG}`} replace />;
  return (
    <I18nProvider lang={lang}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="start" element={<Start />} />
          <Route path="pricing" element={<Pricing />} />
          <Route path="docs" element={<Stub name="docs" />} />
          <Route path="legal" element={<Legal />} />
          <Route path="privacy" element={<Stub name="privacy" />} />
          <Route path="terms" element={<Stub name="terms" />} />
          {import.meta.env.DEV && <Route path="design" element={<Design />} />}
          <Route path="app/signin" element={<SignIn />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </I18nProvider>
  );
}

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to={`/${DEFAULT_LANG}`} replace />} />
      <Route path="/:lang/*" element={<LangRoutes />} />
    </Routes>
  );
}
