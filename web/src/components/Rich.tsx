import { Fragment, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { localePath, type Lang } from "../i18n/locales.ts";

const TOKEN = /\[([^\]]+)\]\(([^)\s]+)\)|`([^`]+)`/g;

/**
 * Turns `[text](/path)` into a language-aware link, `[text](mailto:...)` or an https address into
 * a plain link, and `` `code` `` into inline code. It is the only markup the locale strings use,
 * so translators keep the sentence in one piece.
 */
export function Rich({ text, lang }: { text: string; lang: Lang }): ReactNode {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(TOKEN)) {
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const [, label, href, code] = m;
    if (code !== undefined) {
      out.push(<code key={at}>{code}</code>);
    } else if (href.startsWith("/")) {
      out.push(
        <Link key={at} to={localePath(lang, href)}>
          {label}
        </Link>,
      );
    } else {
      out.push(
        <a key={at} href={href}>
          {label}
        </a>,
      );
    }
    last = at + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out.map((n, i) => <Fragment key={i}>{n}</Fragment>);
}
