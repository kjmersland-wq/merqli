// "Copy as a prompt for your coding assistant": plain text, no secrets, no site address unless the
// person typed one. Pure: `t` is the page language's translate function.
import { langPrefix, type Lang } from "../i18n/locales.ts";

export type T = (key: string, vars?: Record<string, string | number>) => string;

export interface PromptInput {
  lang: Lang;
  providerId: string;
  providerName: string;
  /** Answers already given in Match & Ready, as short readable lines ("Country: PL"). */
  facts?: string[];
  /** Only set when the person typed their own site address. */
  siteUrl?: string;
}

export function buildPrompt(t: T, input: PromptInput): string {
  const vars = { provider: input.providerName, id: input.providerId, lang: input.lang, lang_prefix: langPrefix(input.lang) };
  const lines = [t("guide.prompt.intro", vars), "", t("guide.prompt.tools", vars)];
  const facts = [...(input.facts ?? [])];
  if (input.siteUrl) facts.push(t("guide.prompt.site", { url: input.siteUrl }));
  if (facts.length) lines.push("", t("guide.prompt.facts"), ...facts.map((f) => `- ${f}`));
  lines.push("", t("guide.prompt.rules", vars));
  return lines.join("\n");
}

/** Strings that look like a secret key. A prompt must never contain one. */
export const KEY_PATTERN =
  /\b(?:sk|rk|pk)_(?:test|live)_[A-Za-z0-9]{6,}|\b(?:dodo|pdl|creem|polar)_[a-z]*_?[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9+/=]{8,}|-----BEGIN [A-Z ]*KEY-----/;

export interface ClipboardLike {
  writeText(text: string): Promise<void>;
}

/** Copy text; true when it worked. The caller announces "Copied" only then. */
export async function copyText(text: string, clipboard: ClipboardLike | null | undefined): Promise<boolean> {
  if (!clipboard) return false;
  try {
    await clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
