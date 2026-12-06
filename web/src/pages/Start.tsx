import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { recommend, type Recommendation } from "../match";
import { streamScan, ScanUnavailable } from "../start/api";
import { Form, INITIAL_FORM, normalizeUrl, priceToMinor, toAnswers, type FormState } from "../start/Form";
import { reportMarkdown } from "../start/report";
import { Results, type ScanState } from "../start/Results";

const IDLE: ScanState = { phase: "idle", checks: [], result: null, report: null, error: null };

export function Start() {
  const { lang, t } = useI18n();
  const [form, setForm] = useState<FormState>(INITIAL_FORM);
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [scan, setScan] = useState<ScanState>(IDLE);
  const [urlError, setUrlError] = useState(false);
  const [scanUrl, setScanUrl] = useState("");
  const abort = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const runScan = useCallback(async (url: string, answers: Recommendation["answers"]) => {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setScan({ phase: "running", checks: [], result: null, report: null, error: null });
    try {
      await streamScan(
        url,
        answers,
        (event) => {
          if (event.kind === "check") {
            setScan((s) => ({ ...s, checks: [...s.checks, event.check] }));
          } else if (event.kind === "done") {
            // A bad or unsafe address ends here: there is no report event after an error.
            setScan((s) => ({ ...s, result: event.result, phase: event.result.error ? "done" : s.phase }));
          } else {
            setScan((s) => ({ ...s, phase: "done", report: event.report }));
          }
        },
        controller.signal,
      );
      setScan((s) => (s.phase === "running" ? { ...s, phase: "done" } : s));
    } catch (error) {
      if (controller.signal.aborted) return;
      setScan({
        phase: "error",
        checks: [],
        result: null,
        report: null,
        error: error instanceof ScanUnavailable ? error.message : "network",
      });
    }
  }, []);

  const submit = () => {
    const url = normalizeUrl(form.url);
    if (url === null || priceToMinor(form.price) === null) {
      setUrlError(url === null);
      return;
    }
    setUrlError(false);
    // Matching is local: it never waits on the network and works without the API.
    const result = recommend(toAnswers(form));
    setRec(result);
    setScanUrl(url);
    window.setTimeout(() => heading.current?.focus(), 0);
    if (url) void runScan(url, result.answers);
    else setScan(IDLE);
  };

  const restart = () => {
    abort.current?.abort();
    setRec(null);
    setScan(IDLE);
  };

  const copy = async (): Promise<boolean> => {
    if (!rec) return false;
    try {
      await navigator.clipboard.writeText(reportMarkdown(lang, rec, scan.report));
      return true;
    } catch {
      return false;
    }
  };

  return (
    <>
      <div className="page-head">
        <span className="eyebrow">{t("start.eyebrow")}</span>
        <h1>{t("start.title")}</h1>
        <p className="lead">{t("start.lead")}</p>
      </div>
      <div className="start-layout">
        <div className="card start-card">
          <Form
            form={form}
            onChange={setForm}
            onSubmit={submit}
            busy={scan.phase === "running"}
            urlError={urlError}
          />
        </div>
        {rec && (
          <Results
            rec={rec}
            scan={scan}
            hasUrl={scanUrl !== ""}
            onAgain={() => scanUrl && void runScan(scanUrl, rec.answers)}
            onRestart={restart}
            onCopy={copy}
            headingRef={heading}
          />
        )}
      </div>
    </>
  );
}
