import { useI18n } from "../i18n/I18nProvider";
import { isStale, providerData, sourceFor } from "../match";
import { formatDate } from "./format";

/** "Rules checked <date>" from this provider's own date, plus a warning after 120 days. */
export function Freshness({ providerId, today }: { providerId: string; today?: Date }) {
  const { lang, t } = useI18n();
  const provider = providerData.providers.find((p) => p.id === providerId);
  if (!provider) return null;
  const stale = isStale(provider.verified_at, today);
  const [source] = sourceFor(provider, "fees");
  return (
    <p className="muted small freshness">
      {t("start.rules_checked", { date: formatDate(lang, provider.verified_at) })}
      {stale && (
        <>
          {" "}
          <span className="badge badge-warning">{t("start.stale")}</span>
          {source && (
            <>
              {" "}
              <a href={source} target="_blank" rel="noreferrer noopener">
                {t("start.stale.link")}
              </a>
            </>
          )}
        </>
      )}
    </p>
  );
}
