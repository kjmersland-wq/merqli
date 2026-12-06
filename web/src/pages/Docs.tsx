import { Rich } from "../components/Rich";
import { useI18n } from "../i18n/I18nProvider";

type Props = { name: string; sections: readonly string[]; draft?: boolean; lead?: boolean };

/** A text page (legal notice, terms, privacy, refunds, contact). All copy lives in locales/. */
function TextPage({ name, sections, draft = false, lead = false }: Props) {
  const { lang, t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t(`${name}.title`)}</h1>
        {lead && <p className="lead">{t(`${name}.lead`)}</p>}
      </div>
      {draft && (
        <p className="notice" role="note">
          {t("legal.draft")}
        </p>
      )}
      <div className="card narrow legal">
        {sections.map((id) => (
          <section key={id}>
            <h2>{t(`${name}.${id}.heading`)}</h2>
            <p>
              <Rich text={t(`${name}.${id}.body`)} lang={lang} />
            </p>
          </section>
        ))}
      </div>
    </>
  );
}

export const Legal = () => (
  <TextPage name="legal" sections={["operator", "contact", "status", "payments"]} draft />
);
export const Terms = () => (
  <TextPage
    name="terms"
    sections={["operator", "service", "orders", "refunds", "use", "liability", "law"]}
    draft
    lead
  />
);
export const Privacy = () => (
  <TextPage
    name="privacy"
    sections={["controller", "site", "scan", "payments", "keys", "hosting", "rights"]}
    draft
    lead
  />
);
export const Refund = () => (
  <TextPage name="refund" sections={["pro", "monitor", "how", "processor", "free"]} draft lead />
);
export const Contact = () => (
  <TextPage name="contact" sections={["email", "reply", "operator"]} lead />
);
