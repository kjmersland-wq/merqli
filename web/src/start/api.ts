import type { Answers } from "../match";
import type { ScanEvent } from "./types";

/**
 * Where the scan API lives. Empty means "same origin" (the dev mock, or a custom-domain route).
 * On workers.dev it is the separate ``merqli-api`` Worker (docs/DEPLOY.md, Part C).
 */
export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  (import.meta.env.DEV ? "" : "https://merqli-api.kjmersland.workers.dev");

export class ScanUnavailable extends Error {}

/** Parse a server-sent-events body into events as they arrive. */
export async function streamScan(
  url: string,
  answers: Answers,
  onEvent: (event: ScanEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/scan`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ url, answers }),
      signal,
    });
  } catch (error) {
    if (signal.aborted) throw error;
    throw new ScanUnavailable("network");
  }
  if (response.status === 429) throw new ScanUnavailable("rate_limited");
  if (!response.ok || !response.body) throw new ScanUnavailable(`http_${response.status}`);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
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
