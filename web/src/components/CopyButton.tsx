import { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { copyText } from "../guide/prompt";

/**
 * A button that copies `text` and says "Copied" in a polite live region, so screen readers hear it
 * without the focus moving. `label` is the visible text; `describe` names what is copied.
 */
export function CopyButton({
  text,
  label,
  describe,
  className = "btn btn-secondary btn-small",
}: {
  text: string;
  label: string;
  describe?: string;
  className?: string;
}) {
  const { t } = useI18n();
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const onClick = async () => {
    const ok = await copyText(text, typeof navigator === "undefined" ? null : navigator.clipboard);
    setState(ok ? "copied" : "failed");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState("idle"), 2500);
  };

  return (
    <span className="copy-wrap">
      <button type="button" className={className} onClick={onClick} aria-label={describe ? `${label}: ${describe}` : undefined}>
        {state === "copied" ? t("guide.copied") : label}
      </button>
      <span className="sr-only" role="status" aria-live="polite">
        {state === "copied" ? t("guide.copied") : state === "failed" ? t("guide.copy_failed") : ""}
      </span>
    </span>
  );
}
