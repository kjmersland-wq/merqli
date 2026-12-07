import type { Answers } from "../match";
import type { ScanEvent } from "./types";

const WORKERS_DEV_API = "https://merqli-api.kjmersland.workers.dev";

/**
 * Where the scan API lives, one rule:
 * 1. ``VITE_API_BASE`` wins when it is set at all. An empty value means "same origin", so a later
 *    ``merqli.com/api/*`` route (docs/DEPLOY.md, option C) can be switched on without a rewrite.
 * 2. Local dev (``npm run dev``) is same origin: the mock API answers.
 * 3. Everywhere else, merqli.com and workers.dev alike, the page calls the ``merqli-api`` Worker.
 *    CORS on that Worker lists both site origins (``ALLOWED_ORIGINS``).
 */
export function apiBase(
  override: string | undefined = (import.meta.env as Record<string, unknown> | undefined)
    ?.VITE_API_BASE as string | undefined,
  dev: boolean = (import.meta.env as Record<string, unknown> | undefined)?.DEV === true,
): string {
  if (override !== undefined) return override;
  return dev ? "" : WORKERS_DEV_API;
}

export class ScanUnavailable extends Error {}

export type ScanTimeouts = { headersMs: number; idleMs: number };
const DEFAULT_TIMEOUTS: ScanTimeouts = { headersMs: 15_000, idleMs: 30_000 };

/**
 * Parse a server-sent-events body into events as they arrive. Never hangs: if the API sends no
 * response within ``headersMs``, or goes quiet for ``idleMs``, it throws ScanUnavailable("timeout")
 * and the page shows the "scan not available" message.
 */
export async function streamScan(
  url: string,
  answers: Answers,
  onEvent: (event: ScanEvent) => void,
  signal: AbortSignal,
  timeouts: ScanTimeouts = DEFAULT_TIMEOUTS,
): Promise<void> {
  const inner = new AbortController();
  let timedOut = false;
  const onAbort = () => inner.abort();
  signal.addEventListener("abort", onAbort);
  let timer: ReturnType<typeof setTimeout> | undefined;
  const arm = (ms: number) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      timedOut = true;
      inner.abort();
    }, ms);
  };
  try {
    arm(timeouts.headersMs);
    let response: Response;
    try {
      response = await fetch(`${apiBase()}/api/scan`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ url, answers }),
        signal: inner.signal,
      });
    } catch (error) {
      if (signal.aborted) throw error;
      throw new ScanUnavailable(timedOut ? "timeout" : "network");
    }
    if (response.status === 429) throw new ScanUnavailable("rate_limited");
    if (!response.ok || !response.body) throw new ScanUnavailable(`http_${response.status}`);
    arm(timeouts.idleMs);
    await readEvents(response.body, onEvent, () => arm(timeouts.idleMs)).catch((error: unknown) => {
      if (signal.aborted) throw error;
      throw new ScanUnavailable(timedOut ? "timeout" : "network");
    });
  } finally {
    clearTimeout(timer);
    signal.removeEventListener("abort", onAbort);
  }
}

async function readEvents(
  body: NonNullable<Response["body"]>,
  onEvent: (event: ScanEvent) => void,
  onChunk: () => void,
): Promise<void> {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    onChunk();
    buffer += value;
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.+)$/m.exec(block)?.[1];
      if (!event || !data) continue;
      const parsed = JSON.parse(data) as Record<string, unknown>;
      if (event === "check") onEvent({ kind: "check", check: parsed.check as never });
      else if (event === "done") onEvent({ kind: "done", result: parsed.result as never });
      else if (event === "report") onEvent({ kind: "report", report: parsed as never });
    }
  }
}
