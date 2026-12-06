// Writes every public page as static HTML, plus 404.html and sitemap.xml, after `vite build`.
// Run by `npm run build`; needs dist/ (client build) and dist-ssr/ (server build of the same app).
import { mkdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

const dist = "dist";
const ssr = pathToFileURL(join("dist-ssr", "entry-server.js")).href;
const { render, routes, notFound, sitemap } = await import(ssr);

const template = readFileSync(join(dist, "index.html"), "utf8");
if (!template.includes("<!--seo:start-->") || !template.includes('<div id="root"></div>')) {
  throw new Error("dist/index.html lost its seo markers or root element; prerender cannot continue");
}

function page({ lang, url, head, root = "" }) {
  const body = render(url);
  return template
    .replace(/<!--seo:start-->[\s\S]*?<!--seo:end-->/, head)
    .replace(/<html lang="[^"]*"/, `<html lang="${lang}"`)
    .replace('<div id="root"></div>', `<div id="root"${root}>${body}</div>`);
}

function write(file, text) {
  const path = join(dist, file);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, text);
}

let count = 0;
for (const r of routes()) {
  // /en is served from en/index.html, /en/pricing from en/pricing.html ("drop-trailing-slash").
  write(r.page ? `${r.lang}/${r.page}.html` : `${r.lang}/index.html`, page(r));
  count += 1;
}
const nf = notFound();
write("404.html", page({ lang: "en", url: nf.url, head: nf.head, root: ' data-static="404"' }));
// Every page is rebuilt on each deploy, so the build date is the last modification.
write("sitemap.xml", sitemap(new Date().toISOString().slice(0, 10)));
// The empty app shell is only a template. "/" is redirected, so it must not be served as a page.
rmSync(join(dist, "index.html"));
rmSync("dist-ssr", { recursive: true, force: true });
console.log(`prerendered ${count} pages, 404.html and sitemap.xml`);
