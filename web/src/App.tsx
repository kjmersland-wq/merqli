import { lazy } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DEFAULT_LANG, LANG_IDS, type Lang } from "./i18n/locales.ts";
import { I18nProvider } from "./i18n/I18nProvider";
import { GuideOverview, GuideProviderPage } from "./pages/Guide";
import { Home } from "./pages/Home";
import { NotFound } from "./pages/NotFound";
import { Contact, DocsPage, Legal, Privacy, Refund, Terms } from "./pages/Docs";
import { SignIn } from "./pages/SignIn";
import { Pricing } from "./pages/Pricing";
import { Start } from "./pages/Start";

// Dev-only style guide. In production builds the route and the module are removed.
const Design = import.meta.env.DEV
  ? lazy(() => import("./pages/Design").then((m) => ({ default: m.Design })))
  : () => null;

function LangRoutes({ lang }: { lang: Lang }) {
  return (
    <I18nProvider lang={lang}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="start" element={<Start />} />
          <Route path="pricing" element={<Pricing />} />
          <Route path="docs" element={<DocsPage />} />
          <Route path="guide" element={<GuideOverview />} />
          <Route path="guide/:provider" element={<GuideProviderPage />} />
          <Route path="legal" element={<Legal />} />
          <Route path="privacy" element={<Privacy />} />
          <Route path="terms" element={<Terms />} />
          <Route path="refund" element={<Refund />} />
          <Route path="contact" element={<Contact />} />
          {import.meta.env.DEV && <Route path="design" element={<Design />} />}
          <Route path="app/signin" element={<SignIn />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </I18nProvider>
  );
}

/** Client-side safety net only. The real 301s for old addresses are in public/_redirects. */
function RedirectTo({ from, to }: { from: string; to: string }) {
  const { pathname, search, hash } = useLocation();
  const rest = pathname.slice(from.length) || (to ? "" : "/");
  return <Navigate replace to={`${to}${rest}${search}${hash}`} />;
}

export function App() {
  return (
    <Routes>
      <Route path="/en/*" element={<RedirectTo from="/en" to="" />} />
      <Route path="/nb/*" element={<RedirectTo from="/nb" to="/no" />} />
      {LANG_IDS.filter((l) => l !== DEFAULT_LANG).map((l) => (
        <Route key={l} path={`/${l}/*`} element={<LangRoutes lang={l} />} />
      ))}
      <Route path="/*" element={<LangRoutes lang="en" />} />
    </Routes>
  );
}
