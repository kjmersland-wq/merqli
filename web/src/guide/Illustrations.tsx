import type { ReactNode } from "react";
import { useI18n } from "../i18n/I18nProvider";

export type IllKind = "folder" | "key" | "webhook" | "card" | "check" | "shield";

// One small set in the brand style: 1.5px rounded lines, teal accent, no gradients, no photos.
// Colours come from CSS variables, so dark mode follows the theme. Our own marks only; nothing
// here imitates a provider's screen or logo.
const DRAWINGS: Record<IllKind, ReactNode> = {
  folder: (
    <>
      <path d="M12 20h20l6 7h46a3 3 0 0 1 3 3v26a3 3 0 0 1-3 3H15a3 3 0 0 1-3-3V20Z" />
      <path className="acc" d="M26 42h22M26 49h14" />
    </>
  ),
  key: (
    <>
      <circle cx="30" cy="32" r="12" />
      <circle className="acc" cx="30" cy="32" r="3" />
      <path d="M42 32h36M66 32v10M76 32v7" />
    </>
  ),
  webhook: (
    <>
      <rect x="8" y="22" width="26" height="20" rx="3" />
      <path className="acc" d="M34 32h26M54 26l6 6-6 6" />
      <rect x="62" y="12" width="26" height="40" rx="3" />
      <path d="M68 22h14M68 30h14M68 38h8" />
    </>
  ),
  card: (
    <>
      <rect x="10" y="14" width="76" height="40" rx="4" />
      <path d="M10 26h76" />
      <path className="acc" d="M20 42h20M58 42h16" />
    </>
  ),
  check: (
    <>
      <circle cx="20" cy="32" r="9" />
      <circle cx="48" cy="32" r="9" />
      <circle cx="76" cy="32" r="9" />
      <path d="M29 32h10M57 32h10" />
      <path className="acc" d="M16 32l3 3 5-6M44 32l3 3 5-6M72 32l3 3 5-6" />
    </>
  ),
  shield: (
    <>
      <path d="M48 8l24 8v18c0 14-10 22-24 26C34 56 24 48 24 34V16l24-8Z" />
      <path className="acc" d="M38 33l8 8 14-16" />
    </>
  ),
};

/** `decorative` hides it from screen readers (the heading next to it says the same thing). */
export function Ill({ kind, decorative = true }: { kind: IllKind; decorative?: boolean }) {
  const { t } = useI18n();
  const id = `ill-${kind}`;
  return (
    <svg
      className="ill"
      viewBox="0 0 96 64"
      width="96"
      height="64"
      role={decorative ? undefined : "img"}
      aria-hidden={decorative ? "true" : undefined}
      aria-labelledby={decorative ? undefined : `${id}-t ${id}-d`}
      focusable="false"
    >
      <title id={`${id}-t`}>{t(`guide.ill.${kind}.title`)}</title>
      <desc id={`${id}-d`}>{t(`guide.ill.${kind}.desc`)}</desc>
      {DRAWINGS[kind]}
    </svg>
  );
}
