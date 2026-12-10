import { useLocation } from "react-router-dom";
import { useI18n } from "../i18n/I18nProvider";
import { stripLang } from "../i18n/locales.ts";
import { pageOf, urlFor } from "../seo";
import { CopyButton } from "./CopyButton";

/** Network names are brand names and are not translated. Plain links: no scripts, no trackers. */
const NETWORKS = [
  { id: "LinkedIn", href: (u: string) => `https://www.linkedin.com/sharing/share-offsite/?url=${u}` },
  { id: "X", href: (u: string, x: string) => `https://twitter.com/intent/tweet?url=${u}&text=${x}` },
  { id: "Facebook", href: (u: string) => `https://www.facebook.com/sharer/sharer.php?u=${u}` },
  { id: "Bluesky", href: (u: string, x: string) => `https://bsky.app/intent/compose?text=${x}%20${u}` },
  { id: "Reddit", href: (u: string, x: string) => `https://www.reddit.com/submit?url=${u}&title=${x}` },
  { id: "WhatsApp", href: (u: string, x: string) => `https://wa.me/?text=${x}%20${u}` },
] as const;

const SHAREABLE = ["", "start", "pricing", "docs", "guide"];

/** A row of share links for the current page, using its canonical URL. */
export function ShareRow() {
  const { lang, t } = useI18n();
  const { pathname } = useLocation();
  const page = pageOf(stripLang(pathname));
  // Share links belong on the pages worth sharing, not on legal pages.
  if (page === null || !SHAREABLE.some((p) => page === p || page.startsWith(`${p}/`))) return null;
  const url = urlFor(lang, page);
  const u = encodeURIComponent(url);
  const text = t("share.text");
  const x = encodeURIComponent(text);
  return (
    <section className="share-row" aria-label={t("share.title")}>
      <h2 className="share-title">{t("share.title")}</h2>
      <ul>
        {NETWORKS.map((n) => (
          <li key={n.id}>
            <a
              className="btn btn-secondary btn-small"
              href={n.href(u, x)}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={t("share.aria", { network: n.id })}
            >
              {n.id}
            </a>
          </li>
        ))}
        <li>
          <a
            className="btn btn-secondary btn-small"
            href={`mailto:?subject=${x}&body=${u}`}
            aria-label={t("share.aria", { network: t("share.email") })}
          >
            {t("share.email")}
          </a>
        </li>
        <li>
          <CopyButton text={url} label={t("share.copy")} />
        </li>
      </ul>
    </section>
  );
}
