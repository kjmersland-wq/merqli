#!/usr/bin/env python3
"""List user-visible strings in web/src and web/index.html that bypass the locale files (stdlib only).

Heuristics, tuned for this repo (React + t("key")):
  * JSX text between tags that contains letters and is not a {expression}
  * string literals in aria-label / title / alt / placeholder / aria-description attributes
  * `toLocale*`, `Intl.*` calls with a hard-coded "en"/"nb" locale, and `lang === "nb"` style branches
  * `/${lang}` path templates (must go through the locale-path helper after the migration)
  * static English in index.html outside the <!--seo:start--> block (e.g. og:image:alt)
Allowlist: lines containing `i18n-ignore`, code blocks (<pre>/<code>), test files, pages/Design.tsx (dev only).
Usage:  python tools/find_hardcoded.py [web]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "web")
JSX_TEXT = re.compile(r">\s*([A-Za-zÀ-ž][^<>{}=;]{2,}?)\s*<")
ATTR = re.compile(
    r"""\b(aria-label|aria-description|title|alt|placeholder)=("([^"{}]+)"|'([^'{}]+)')"""
)
LOCALE_LITERAL = re.compile(
    r"""(?:toLocale\w*|Intl\.\w+)\(\s*["'](en|nb|no)\b|lang\s*[!=]==?\s*["'](en|nb|no)["']"""
)
LANG_PATH = re.compile(
    r"[`'\"]/\$\{lang\}|`/\$\{code\}|\$\{SITE\}/\$\{lang\}|merqli\.com/\$\{lang\}"
)
CODEISH = re.compile(r"^[\w./:@#%&?=+-]+$")

hits: list[tuple[str, int, str, str]] = []
for path in sorted(root.rglob("*")):
    if path.suffix not in {".ts", ".tsx", ".html"} or {
        "node_modules",
        "dist",
        "dist-ssr",
        "generated",
    } & set(path.parts):
        continue
    if (
        path.name.endswith(".test.ts")
        or path.name == "Design.tsx"
        or path.parts[-2:] == ("dev", "mockApi.ts")
    ):
        continue
    text = path.read_text(encoding="utf-8")
    if path.name == "index.html":
        text = re.sub(r"<!--seo:start-->.*?<!--seo:end-->", "", text, flags=re.S)
    for n, line in enumerate(text.splitlines(), 1):
        if "i18n-ignore" in line or line.strip().startswith(("//", "*", "/*", "import ")):
            continue
        if path.suffix == ".html":
            for m in re.finditer(
                r'(?:property="og:(?:title|description|image:alt)"|name="(?:description|twitter:(?:title|description|image:alt))"|\balt)\s[^>]*?content="([^"]*[A-Za-z]{3,}[^"]*)"|\balt="([^"]*[A-Za-z]{3,}[^"]*)"',
                line,
            ):
                hits.append((str(path), n, "html-literal", line.strip()[:110]))
            continue
        for m in JSX_TEXT.finditer(line):
            s = m.group(1).strip()
            if not CODEISH.match(s) and not re.fullmatch(r"[\W\d_]+", s):
                hits.append((str(path), n, "jsx-text", s))
        for m in ATTR.finditer(line):
            s = m.group(3) or m.group(4)
            if not CODEISH.match(s):
                hits.append((str(path), n, f"attr {m.group(1)}", s))
        if LOCALE_LITERAL.search(line):
            hits.append((str(path), n, "hard-coded locale", line.strip()[:110]))
        if LANG_PATH.search(line):
            hits.append((str(path), n, "lang path template", line.strip()[:110]))

for p, n, kind, s in hits:
    print(f"{p}:{n}: [{kind}] {s}")
print(f"{len(hits)} finding(s)")
sys.exit(1 if hits else 0)
