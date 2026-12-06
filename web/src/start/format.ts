import { DEFAULT_LANG, LOCALES, type Lang } from "../i18n/config";
import { formatDate, formatMoney } from "./format-core.ts";

export { formatDate, formatMoney };

/** Port of ``merqli.messages.render``: ``t:<key>`` translates, ``money:<minor>:<cur>`` formats. */
export function renderMessage(lang: Lang, key: string, params: Record<string, string> = {}): string {
  const text = LOCALES[lang][key] ?? LOCALES[DEFAULT_LANG][key] ?? key;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    if (value === undefined) return whole;
    if (value.startsWith("t:")) return renderMessage(lang, value.slice(2));
    const money = /^money:(-?\d+):([a-z]{3})$/.exec(value);
    if (money) return formatMoney(lang, { amount: Number(money[1]), currency: money[2] as string });
    return value;
  });
}
