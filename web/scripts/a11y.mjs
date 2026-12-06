// Accessibility check of the prerendered pages with axe-core (WCAG 2.x A and AA rules).
// Runs on the HTML in dist/ without a browser, so it catches structure problems: missing names,
// labels, landmarks, heading order, duplicate ids, bad ARIA. Colour contrast needs real layout and
// is covered by the design tokens (docs and tokens.css list the measured ratios), so it is off here.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import axe from "axe-core";
import { JSDOM } from "jsdom";

const dist = "dist";
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (name.endsWith(".html")) files.push(path);
  }
})(dist);

let failures = 0;
for (const file of files.sort()) {
  const dom = new JSDOM(readFileSync(file, "utf8"), { runScripts: "outside-only", pretendToBeVisual: true });
  dom.window.HTMLCanvasElement.prototype.getContext = () => null; // jsdom has no canvas; axe only probes it
  dom.window.eval(axe.source);
  const results = await dom.window.axe.run(dom.window.document, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] },
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  for (const v of results.violations) {
    failures += 1;
    console.error(`${file}: ${v.id} (${v.impact}): ${v.help}`);
    for (const node of v.nodes.slice(0, 3)) console.error(`    ${node.target.join(" ")}`);
  }
  dom.window.close();
}
console.log(`axe: ${files.length} pages checked, ${failures} violations`);
process.exit(failures ? 1 : 0);
