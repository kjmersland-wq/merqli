import { Rich } from "../components/Rich";
import { useI18n } from "../i18n/I18nProvider";

type Props = { name: string; sections: readonly string[]; lead?: boolean };

/** A text page (legal notice, terms, privacy, refunds, contact). All copy lives in locales/. */
function TextPage({ name, sections, lead = false }: Props) {
  const { lang, t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t(`${name}.title`)}</h1>
        {lead && <p className="lead">{t(`${name}.lead`)}</p>}
      </div>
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
  <TextPage name="legal" sections={["operator", "contact", "status", "payments"]} />
);
export const Terms = () => (
  <TextPage
    name="terms"
    sections={["operator", "service", "orders", "refunds", "use", "liability", "law"]}
    lead
  />
);
export const Privacy = () => (
  <TextPage
    name="privacy"
    sections={["controller", "site", "scan", "payments", "keys", "hosting", "rights"]}
    lead
  />
);
export const Refund = () => (
  <TextPage name="refund" sections={["status", "pro", "monitor", "how", "processor", "free"]} lead />
);
export const Contact = () => (
  <TextPage name="contact" sections={["hello", "support", "reply", "operator"]} lead />
);

const INSTALL = `git clone https://github.com/kjmersland-wq/merqli.git
cd merqli
pip install -e .`;
const FIRST = "merqli check https://your-site.example";

/** Short docs page: how to install and the first command. Commands are code, the rest is locales/. */
export function DocsPage() {
  const { lang, t } = useI18n();
  const para = (id: string) => (
    <p>
      <Rich text={t(`docs.${id}.body`)} lang={lang} />
    </p>
  );
  return (
    <>
      <div className="page-head">
        <h1>{t("docs.title")}</h1>
        <p className="lead">{t("docs.lead")}</p>
      </div>
      <div className="card narrow legal">
        <section>
          <h2>{t("docs.install.heading")}</h2>
          {para("install")}
          <pre className="codeblock">
            <code>{INSTALL}</code>
          </pre>
        </section>
        <section>
          <h2>{t("docs.first.heading")}</h2>
          {para("first")}
          <pre className="codeblock">
            <code>{FIRST}</code>
          </pre>
        </section>
        <section>
          <h2>{t("docs.source.heading")}</h2>
          {para("source")}
        </section>
        <section>
          <h2>{t("docs.more.heading")}</h2>
          {para("more")}
        </section>
      </div>
    </>
  );
}
