import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { recommend, type Recommendation, type TaxHandling } from "../match";
import { streamScan, ScanUnavailable } from "../start/api";
import { Form, initialForm, normalizeUrl, priceToMinor, toAnswers, type FormState } from "../start/Form";
import { suggestCountry } from "../start/examples";
import { reportMarkdown } from "../start/report";
import { Results, type ScanState } from "../start/Results";
import type { CheckResult } from "../start/types";

const IDLE: ScanState = { phase: "idle", checks: [], result: null, report: null, error: null };

export function Start() {
  const { lang, t } = useI18n();
  const [form, setForm] = useState<FormState>(initialForm);
  const [rec, setRec] = useState<Recommendation | null>(null);
  const [scan, setScan] = useState<ScanState>(IDLE);
  const [urlError, setUrlError] = useState(false);
  const [scanUrl, setScanUrl] = useState("");
  const [improved, setImproved] = useState<string[] | null>(null);
  const previous = useRef<CheckResult[] | null>(null);
  const abort = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  // The browser language is read after the first render, so the prerendered page and the first
  // client render are identical (no hydration mismatch).
  useEffect(() => {
    const country = suggestCountry();
    if (country) setForm((f) => (f.country ? f : { ...f, country }));
  }, []);

  const runScan = useCallback(async (url: string, answers: Recommendation["answers"], again = false) => {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setScan((old) => {
      previous.current = again ? old.checks : null;
      return { phase: "running", checks: [], result: null, report: null, error: null };
    });
    setImproved(null);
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
      setScan((s) => {
        const before = previous.current;
        if (before && before.length) {
          const bad = new Set(before.filter((c) => c.status === "fail" || c.status === "warn").map((c) => c.id));
          setImproved(s.checks.filter((c) => c.status === "pass" && bad.has(c.id)).map((c) => t(`scan.check.${c.id}.title`)));
        }
        return s.phase === "running" ? { ...s, phase: "done" } : s;
      });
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
  }, [t]);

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

  // Switching the tax model re-ranks locally. The scan is repeated so readiness follows the list.
  const changeTax = (handling: TaxHandling) => {
    if (!rec) return;
    const result = recommend({ ...rec.answers, tax_handling: handling });
    setRec(result);
    if (scanUrl) void runScan(scanUrl, result.answers);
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
            siteUrl={scanUrl}
            onAgain={() => scanUrl && void runScan(scanUrl, rec.answers, true)}
            improved={improved}
            onRestart={restart}
            onTaxChange={changeTax}
            onCopy={copy}
            headingRef={heading}
          />
        )}
      </div>
    </>
  );
}
