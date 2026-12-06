import type { Lang } from "../i18n/locales.ts";
import type { Money } from "../match/types.ts";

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
