import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CopyButton } from "../components/CopyButton";
import { Rich } from "../components/Rich";
import { Ill, type IllKind } from "../guide/Illustrations";
import { buildGuide, STEP_IDS, type Guide, type GuideStep, type StepId } from "../guide/model";
import { GUIDE_PROVIDERS, isGuideProvider } from "../guide/providers";
import { currentStep, loadProgress, saveProgress, toggleStep } from "../guide/progress";
import { buildPrompt } from "../guide/prompt";
import { useI18n } from "../i18n/I18nProvider";
import { providerData } from "../match";
import { NotFound } from "./NotFound";

const ILL: Record<StepId, IllKind> = {
  fit: "check",
  prepare: "folder",
  account: "key",
  key: "key",
  connect: "webhook",
  test: "card",
  approval: "shield",
  golive: "shield",
  health: "check",
};

/** Steps whose panel is Merqli's own terminal output; the others describe a moment in words. */
const MOCK = new Set<StepId>(["connect", "test", "golive", "health"]);

const DOCTOR_CHECKS = [
  "key_present",
  "key_valid",
  "mode_matches",
  "product",
  "webhook",
  "url_https",
  "url_reachable",
] as const;

type T = ReturnType<typeof useI18n>["t"];

function Terminal({ command }: { command: string }) {
  const { t } = useI18n();
  return (
    <div className="terminal">
      <pre tabIndex={0}>
        <code>{command}</code>
      </pre>
      <CopyButton text={command} label={t("guide.copy")} describe={command.split("\n")[0]} />
    </div>
  );
}

/** Our own mock of what Merqli prints. Built from the same messages the CLI uses where it can. */
function seeText(step: GuideStep, guide: Guide, t: T, lang: string): string {
  const vars = { provider: guide.providerName, id: guide.providerId };
  if (step.id === "connect") {
    const who = (r: GuideStep["who"][number]) =>
      `  - ${t(`connect.step.${r.id}.title`)}: ${t(r.by === "merqli" ? "connect.plan.automated" : "connect.plan.manual")}, ${t("connect.plan.minutes", { minutes: r.minutes })}`;
    return [t("connect.plan.header", { provider: guide.providerName, mode: "test" }), ...step.who.map(who)].join("\n");
  }
  if (step.id === "test") {
    return [
      `${t("connect.line.checkout_created")}`,
      `${t("connect.line.event_verified", { type: "order.paid" })}`,
    ].join("\n");
  }
  if (step.id === "golive") {
    return [
      t("golive.header", { provider: guide.providerName }),
      ...step.golive.map((item, i) => `  [ ] ${i + 1}. ${item}`),
      "",
      t("golive.remaining"),
    ].join("\n");
  }
  if (step.id === "health") {
    return [
      t("doctor.header", { provider: guide.providerName, mode: "test" }),
      ...DOCTOR_CHECKS.map((c) => `  ✓ ${t(`doctor.${c}.title`)}`),
    ].join("\n");
  }
  void lang;
  return t(`guide.step.${step.id}.see`, vars);
}

function StepFacts({ step, guide }: { step: GuideStep; guide: Guide }) {
  const { lang, t } = useI18n();
  return (
    <>
      {step.checklist.length > 0 && (
        <ul className="checklist">
          {step.checklist.map((id) => (
            <li key={id}>{t(`scan.check.${id}.title`)}</li>
          ))}
        </ul>
      )}
      {step.id === "key" && (
        <>
          {step.permissions.length > 0 && (
            <>
              <p className="small">
                <strong>{t("guide.permissions.label")}</strong>
              </p>
              <ul className="checklist">
                {step.permissions.map((p) => (
                  <li key={p}>
                    <code>{p}</code>
                  </li>
                ))}
              </ul>
            </>
          )}
          {step.unverified.length > 0 && (
            <p className="small muted">{t("guide.permissions.unverified", { list: step.unverified.join(", ") })}</p>
          )}
          {step.prefix && (
            <p className="small muted">
              {t("guide.key.prefix")} <code>{step.prefix}</code>
            </p>
          )}
        </>
      )}
      {step.id === "connect" && (
        <div className="table-wrap">
          <table className="who">
            <caption className="sr-only">{t("guide.who.caption")}</caption>
            <tbody>
              {step.who.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{t(`connect.step.${r.id}.title`)}</th>
                  <td>{t(r.by === "merqli" ? "connect.plan.automated" : "connect.plan.manual")}</td>
                  <td className="muted">{t("connect.plan.minutes", { minutes: r.minutes })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {step.id === "test" && step.cards && (
        <div className="table-wrap">
          <table className="who">
            <caption className="small">{t("guide.cards.label")}</caption>
            <tbody>
              {step.cards.map((c) => (
                <tr key={c.number}>
                  <th scope="row">
                    <code>{c.number}</code>
                  </th>
                  <td className="muted">{c.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {step.id === "approval" && (
        <p className="small">
          <strong>{t("guide.review.label")}</strong>{" "}
          {step.reviewTime ? (step.reviewTime[lang] ?? step.reviewTime.en) : t("guide.review.unknown")}
        </p>
      )}
      {step.id === "golive" && step.golive.length > 0 && (
        <>
          <ol className="checklist">
            {step.golive.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
          <p className="small muted">{t("guide.golive.english")}</p>
          {!guide.hasOps && <p className="small">{t("golive.manual_only")}</p>}
        </>
      )}
      {step.notes.length > 0 && (
        <p className="small muted">
          {t("guide.note.from")} {step.notes.join(" ")}
        </p>
      )}
    </>
  );
}

function StepCard({
  step,
  index,
  guide,
  done,
  onToggle,
}: {
  step: GuideStep;
  index: number;
  guide: Guide;
  done: boolean;
  onToggle: () => void;
}) {
  const { lang, t, path } = useI18n();
  const vars: Record<string, string> = {
    provider: guide.providerName,
    id: guide.providerId,
    time: step.reviewTime ? (step.reviewTime[lang] ?? step.reviewTime.en ?? "") : "",
  };
  const heading = `guide-step-${step.id}`;
  return (
    <li className={`guide-step${done ? " is-done" : ""}`} aria-labelledby={heading}>
      <div className="guide-step-head">
        <Ill kind={ILL[step.id]} />
        <div>
          <p className="guide-step-meta small muted">
            {t("guide.step.n", { n: index + 1, total: STEP_IDS.length })} ·{" "}
            {step.minutes === null ? t("guide.wait") : t("guide.minutes", { minutes: step.minutes })}
          </p>
          <h2 id={heading}>{t(`guide.step.${step.id}.title`, vars)}</h2>
        </div>
      </div>
      <p>
        <Rich text={t(`guide.step.${step.id}.body.${step.variant}`, vars)} lang={lang} />
      </p>
      {step.id === "fit" && (
        <p>
          <Link className="btn btn-secondary" to={path("/start")}>
            {t("guide.fit.cta")}
          </Link>
        </p>
      )}
      <StepFacts step={step} guide={guide} />
      {step.commands.map((c) => (
        <Terminal key={c} command={c} />
      ))}
      <div className="see" role="group" aria-labelledby={`${heading}-see`}>
        <p className="see-label small" id={`${heading}-see`}>
          {t("guide.see")}
        </p>
        <pre className={`see-body${MOCK.has(step.id) ? "" : " see-text"}`}>{seeText(step, guide, t, lang)}</pre>
      </div>
      {step.links.length > 0 && (
        <p className="small guide-links">
          {t("guide.official", { provider: guide.providerName })}:{" "}
          {step.links.map((l, i) => (
            <span key={l.href}>
              {i > 0 && " · "}
              <a href={l.href} target="_blank" rel="noreferrer noopener">
                {t(l.label)}
              </a>
            </span>
          ))}
        </p>
      )}
      <details className="stuck">
        <summary>{t("guide.stuck")}</summary>
        <ul>
          {step.stuck.map((id) => (
            <li key={id}>
              <Rich text={t(`guide.stuck.${id}`, vars)} lang={lang} />
            </li>
          ))}
        </ul>
      </details>
      <label className="done-box">
        <input type="checkbox" checked={done} onChange={onToggle} />
        <span>{t("guide.step.done", { n: index + 1 })}</span>
      </label>
    </li>
  );
}

export function GuideProviderPage() {
  const { provider } = useParams();
  const { lang, t, path } = useI18n();
  const [done, setDone] = useState<StepId[]>([]);
  const id = isGuideProvider(provider) ? provider : null;

  // Progress is read after the first render, so the prerendered page and the first client render
  // match. It lives in this browser's localStorage only.
  useEffect(() => {
    if (id) setDone(loadProgress(window.localStorage, id));
  }, [id]);

  const data = id ? providerData.providers.find((p) => p.id === id) : undefined;
  if (!id || !data || !data.connect) return <NotFound />;
  const guide = buildGuide(data);

  const update = (next: StepId[]) => {
    setDone(next);
    saveProgress(window.localStorage, id, next);
  };
  const n = currentStep(done);
  const complete = done.length === STEP_IDS.length;
  const prompt = buildPrompt(t, { lang, providerId: id, providerName: data.name });

  return (
    <>
      <div className="page-head">
        <p className="small">
          <Link to={path("/guide")}>{t("guide.all")}</Link>
        </p>
        <h1>{t("guide.provider.title", { provider: data.name })}</h1>
        <p className="lead">{t("guide.provider.lead")}</p>
      </div>
      <div className="card guide-progress">
        <p className="guide-progress-label" aria-live="polite">
          {complete ? t("guide.progress.all_done", { total: STEP_IDS.length }) : t("guide.progress.label", { n, total: STEP_IDS.length })}
        </p>
        <progress
          value={done.length}
          max={STEP_IDS.length}
          aria-label={t("guide.progress.bar", { done: done.length, total: STEP_IDS.length })}
        />
        <p className="small muted">{t("guide.progress.note")}</p>
        <div className="guide-actions">
          <CopyButton text={prompt} label={t("guide.prompt.button")} className="btn btn-primary" />
          <button type="button" className="link-button" onClick={() => update([])} disabled={done.length === 0}>
            {t("guide.progress.reset")}
          </button>
        </div>
        <p className="small muted">{t("guide.prompt.hint")}</p>
      </div>
      <ol className="guide-steps">
        {guide.steps.map((step, i) => (
          <StepCard
            key={step.id}
            step={step}
            index={i}
            guide={guide}
            done={done.includes(step.id)}
            onToggle={() => update(toggleStep(done, step.id))}
          />
        ))}
      </ol>
    </>
  );
}

export function GuideOverview() {
  const { t, path } = useI18n();
  const providers = GUIDE_PROVIDERS.map((id) => providerData.providers.find((p) => p.id === id)).filter(
    (p) => p !== undefined,
  );
  return (
    <>
      <div className="page-head">
        <h1>{t("guide.title")}</h1>
        <p className="lead">{t("guide.lead")}</p>
      </div>
      <ul className="provider-list guide-list">
        {providers.map((p) => (
          <li key={p.id} className="card provider-row">
            <h2 className="guide-card-title">{p.name}</h2>
            <p className="muted">{t(`guide.overview.role.${p.role}`)}</p>
            <Link className="btn btn-secondary" to={path(`/guide/${p.id}`)}>
              {t("guide.overview.open", { provider: p.name })}
            </Link>
          </li>
        ))}
      </ul>
      <p className="guide-find">
        <Link to={path("/start")}>{t("guide.overview.find")}</Link>
      </p>
      <p className="small muted">{t("guide.progress.note")}</p>
    </>
  );
}
