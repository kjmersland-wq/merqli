import { DEFAULT_LANG, LOCALES, type Lang } from "../i18n/config";
import type { Money } from "../match";

const SEPARATORS: Record<Lang, [string, string]> = {
  en: [",", "."],
  no: ["\u00a0", ","],
  pl: ["\u00a0", ","],
  sv: ["\u00a0", ","],
  de: [".", ","],
};

/** Same output as Python ``Money.format``: grouped, explicit currency code, never converted. */
export function formatMoney(lang: Lang, money: Money): string {
  const [group, dec] = SEPARATORS[lang];
  const abs = Math.abs(money.amount);
  const whole = Math.trunc(abs / 100)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, group);
  const frac = String(abs % 100).padStart(2, "0");
  const sign = money.amount < 0 ? "-" : "";
  return `${sign}${whole}${dec}${frac} ${money.currency.toUpperCase()}`;
}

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

const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  no: ["jan.", "feb.", "mars", "apr.", "mai", "juni", "juli", "aug.", "sep.", "okt.", "nov.", "des."],
  pl: ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"],
  sv: ["jan.", "feb.", "mars", "apr.", "maj", "juni", "juli", "aug.", "sep.", "okt.", "nov.", "dec."],
  de: ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."],
};

/** Languages that write the day with a trailing dot ("6. des. 2026"). */
const DAY_DOT: ReadonlySet<Lang> = new Set(["no", "de"]);

export function formatDate(lang: Lang, iso: string): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  const month = (MONTHS[lang][m - 1] ?? "") as string;
  return DAY_DOT.has(lang) ? `${d}. ${month} ${y}` : `${d} ${month} ${y}`;
}
