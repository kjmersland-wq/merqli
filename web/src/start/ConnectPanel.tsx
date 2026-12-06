import { Link } from "react-router-dom";
import { CopyButton } from "../components/CopyButton";
import { isGuideProvider } from "../guide/providers";
import { buildPrompt } from "../guide/prompt";
import { useI18n } from "../i18n/I18nProvider";
import { Freshness } from "./Freshness";
import { providerData, type Answers, type Provider, type ProviderMatch } from "../match";

/** First link that is a real URL. A value of "check" means unverified, so it never wins. */
function pick(links: Record<string, string>, names: string[]): string | null {
  for (const name of names) {
    const value = links[name];
    if (typeof value === "string" && value.startsWith("https://")) return value;
  }
  return null;
}

function docsFallback(provider: Provider): string | null {
  return provider.connect?.sources[0] ?? provider.site_source ?? null;
}

export function ConnectPanel({
  match,
  answers,
  siteUrl,
}: {
  match: ProviderMatch;
  answers?: Answers;
  /** Only the address the person typed themselves. */
  siteUrl?: string;
}) {
  const { lang, t, path } = useI18n();
  const provider = providerData.providers.find((p) => p.id === match.provider_id);
  const connect = provider?.connect;
  if (!provider || !connect) return null;

  const automated =
    match.adapter_status === "available" &&
    connect.capabilities.webhook_create === "yes" &&
    connect.capabilities.product_create === "yes";
  const lineKey = automated
    ? "start.connect.line.automated"
    : match.adapter_status === "available"
      ? "start.connect.line.manual"
      : "start.connect.line.coming";

  const signup = pick(connect.links, ["signup_sandbox", "signup"]) ?? docsFallback(provider);
  const keys =
    pick(connect.links, ["keys_test", "keys", "dashboard_keys", "keys_help"]) ?? docsFallback(provider);
  const sandboxNote = typeof connect.test_env.note === "string" ? connect.test_env.note : "";
  const guideId = isGuideProvider(provider.id) ? provider.id : null;
  const facts: string[] = [];
  if (answers?.country) facts.push(t("guide.prompt.fact.country", { v: answers.country }));
  if (answers?.entity) facts.push(t("guide.prompt.fact.entity", { v: answers.entity }));
  if (answers?.sells.length) facts.push(t("guide.prompt.fact.sells", { v: answers.sells.join(", ") }));
  if (answers?.billing) facts.push(t("guide.prompt.fact.billing", { v: answers.billing }));
  const required = provider.site_requirements.filter((r) => r.level === "required");
  const cards = connect.test_cards;

  return (
    <details className="connect-panel">
      <summary>{t("start.connect.toggle", { provider: provider.name })}</summary>
      <p>{t(lineKey, { provider: provider.name })}</p>
      {guideId && (
        <p>
          <Link to={path(`/guide/${guideId}`)}>{t("start.connect.guide", { provider: provider.name })}</Link>
        </p>
      )}
      <Freshness providerId={provider.id} />
      <ul className="connect-links">
        {signup && (
          <li>
            <a href={signup} target="_blank" rel="noreferrer noopener">
              {t("start.connect.signup")}
            </a>
          </li>
        )}
        {keys && (
          <li>
            <a href={keys} target="_blank" rel="noreferrer noopener">
              {t("start.connect.keys")}
            </a>
          </li>
        )}
      </ul>
      {sandboxNote && <p className="muted small">{t("start.connect.sandbox_note", { note: sandboxNote })}</p>}
      {required.length > 0 && (
        <>
          <p className="small">
            <strong>{t("start.connect.checklist")}</strong>
          </p>
          <ul className="checklist">
            {required.map((r) => (
              <li key={r.id}>{t(`scan.check.${r.id}.title`)}</li>
            ))}
          </ul>
        </>
      )}
      <p className="small">
        <strong>{t("start.connect.cards")}</strong>
      </p>
      {cards === "check" ? (
        <p className="muted small">{t("start.connect.cards.none")}</p>
      ) : (
        <ul className="checklist">
          {cards.map((c) => (
            <li key={c.number}>
              <code>{c.number}</code> <span className="muted">{c.note}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="small muted">{t("start.connect.install")}</p>
      <pre className="copy-text">pip install merqli</pre> {/* i18n-ignore: a shell command */}
      {guideId && (
        <p>
          <CopyButton
            text={buildPrompt(t, { lang, providerId: guideId, providerName: provider.name, facts, siteUrl })}
            label={t("start.connect.prompt")}
          />
        </p>
      )}
    </details>
  );
}
