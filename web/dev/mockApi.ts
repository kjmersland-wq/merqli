// Dev-only mock of the scan API (`npm run dev`). Streams a canned scan so the /start page can be
// built and tried without the Python Worker. Never part of the production bundle.
//
//   address contains "ready"            -> a site that passes everything
//   address contains "private"/"local"  -> the SSRF refusal
//   anything else                       -> a site missing its refund policy
import { readFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";

const fixture = (name: string) =>
  JSON.parse(readFileSync(new URL(`./fixtures/scan_${name}.json`, import.meta.url), "utf8")) as {
    events: { kind: string }[];
    report: unknown;
  };

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function body(req: IncomingMessage): Promise<{ url?: string }> {
  let text = "";
  for await (const chunk of req) text += chunk;
  try {
    return JSON.parse(text) as { url?: string };
  } catch {
    return {};
  }
}

export function mockApi(): Plugin {
  return {
    name: "merqli-mock-api",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use("/api/scan", async (req: IncomingMessage, res: ServerResponse) => {
        if (req.method !== "POST") {
          res.statusCode = 405;
          res.end();
          return;
        }
        const { url = "" } = await body(req);
        res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" });
        const send = (event: string, data: unknown) =>
          res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
        if (/private|local/i.test(url)) {
          await sleep(200);
          send("done", {
            kind: "done",
            check: null,
            result: { url, final_url: null, error: "blocked_address", spa_shell: false, pages: [], checks: [], elapsed_ms: 1 },
          });
          res.end();
          return;
        }
        const data = fixture(/ready/i.test(url) ? "ready" : "issues");
        for (const event of data.events) {
          await sleep(event.kind === "done" ? 150 : 140);
          send(event.kind, event);
        }
        send("report", data.report);
        res.end();
      });
    },
  };
}
