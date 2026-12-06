import { Fragment, type ReactNode } from "react";
import { Link } from "react-router-dom";

const LINK = /\[([^\]]+)\]\(([^)\s]+)\)/g;

/**
 * Turns `[text](/path)` into a language-aware link and `[text](mailto:...)` into a mail link.
 * It is the only markup the locale strings use, so translators keep the sentence in one piece.
 */
export function Rich({ text, lang }: { text: string; lang: string }): ReactNode {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(LINK)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const [, label, href] = m;
    out.push(
      href.startsWith("/") ? (
        <Link key={at} to={`/${lang}${href}`}>
          {label}
        </Link>
      ) : (
        <a key={at} href={href}>
          {label}
        </a>
      ),
    );
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out.map((n, i) => <Fragment key={i}>{n}</Fragment>);
}
