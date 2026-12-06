import { useMemo, type FormEvent } from "react";
import { useI18n } from "../i18n/I18nProvider";
import {
  ENTITY_TYPES,
  PRODUCT_CATEGORIES,
  type AnswersInput,
  type Billing,
  type Buyers,
  type EntityType,
  type MonthlySales,
  type ProductCategory,
  type TaxHandling,
} from "../match";
import { TaxExplainer } from "./TaxExplainer";
import { countryOptions } from "./countries";
import { COMPANY, SOLE_TRADER, suggestCountry } from "./examples";

export interface FormState {
  url: string;
  country: string;
  entity: EntityType | "";
  sells: ProductCategory[];
  price: string;
  currency: string;
  billing: Billing;
  licenseKeys: boolean;
  tax: TaxHandling;
  monthlySales: MonthlySales | "";
  buyers: Buyers;
}

export const initialForm = (): FormState => ({
  url: "",
  country: suggestCountry(),
  entity: "",
  sells: [],
  price: "29",
  currency: "usd",
  billing: "both",
  licenseKeys: false,
  tax: "unsure",
  monthlySales: "",
  buyers: "worldwide",
});

const CURRENCIES = ["usd", "eur", "gbp", "nok", "pln", "sek", "dkk"];
const BILLINGS: Billing[] = ["one_time", "subscription", "both"];
const TAX_CHOICES: TaxHandling[] = ["mor", "self", "unsure"];
const MONTHLY_SALES: MonthlySales[] = ["under_20", "20_to_200", "over_200"];
const BUYERS: Buyers[] = ["mostly_home_country", "eu", "worldwide"];

/** "29" or "29.50" to minor units without floating point. Returns null when invalid. */
export function priceToMinor(text: string): number | null {
  const m = /^(\d{1,7})(?:[.,](\d{1,2}))?$/.exec(text.trim());
  if (!m) return null;
  const minor = Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0"));
  return minor > 0 ? minor : null;
}

/** Add https:// when missing; return null when it clearly is not a web address. */
export function normalizeUrl(text: string): string | null {
  const trimmed = text.trim();
  if (!trimmed) return "";
  const withScheme = /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  return /^https?:\/\/[^\s/.]+(\.[^\s/.]+)+(\/\S*)?$/i.test(withScheme) ? withScheme : null;
}

export function toAnswers(form: FormState): AnswersInput {
  return {
    country: form.country || null,
    entity: form.entity || null,
    sells: form.sells,
    price_minor: priceToMinor(form.price) ?? 2900,
    currency: form.currency,
    billing: form.billing,
    needs_license_keys: form.licenseKeys,
    tax_handling: form.tax,
    monthly_sales: form.monthlySales || null,
    buyers: form.buyers,
  };
}

function entityHint(entity: EntityType, country: string, t: (k: string, v?: Record<string, string>) => string) {
  const example = entity === "sole_trader" ? SOLE_TRADER[country] : entity === "company" ? COMPANY[country] : undefined;
  return example ? t(`start.entity.${entity}.hint_example`, { example }) : t(`start.entity.${entity}.hint`);
}

interface Props {
  form: FormState;
  onChange: (next: FormState) => void;
  onSubmit: () => void;
  busy: boolean;
  urlError: boolean;
}

export function Form({ form, onChange, onSubmit, busy, urlError }: Props) {
  const { lang, t } = useI18n();
  const countries = useMemo(() => countryOptions(lang), [lang]);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    onChange({ ...form, [key]: value });
  const toggleSell = (item: ProductCategory) =>
    set("sells", form.sells.includes(item) ? form.sells.filter((s) => s !== item) : [...form.sells, item]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit();
  };

  return (
    <form className="start-form" onSubmit={submit} aria-label={t("start.form.label")} noValidate>
      <div className="field">
        <label htmlFor="start-url">{t("start.url.label")}</label>
        <input
          id="start-url"
          className="input"
          type="url"
          inputMode="url"
          autoComplete="off"
          spellCheck={false}
          placeholder={t("start.url.placeholder")}
          value={form.url}
          onChange={(e) => set("url", e.target.value)}
          aria-describedby="start-url-hint"
          aria-invalid={urlError || undefined}
        />
        <p id="start-url-hint" className={urlError ? "field-error" : "muted small"}>
          {urlError ? t("start.error.url") : t("start.url.hint")}
        </p>
      </div>

      <div className="field">
        <label htmlFor="start-country">{t("start.q.country")}</label>
        <select
          id="start-country"
          className="input"
          value={form.country}
          onChange={(e) => set("country", e.target.value)}
        >
          <option value="">{t("start.country.placeholder")}</option>
          {countries.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="tap-group">
        <legend>{t("start.q.entity")}</legend>
        <div className="tap-grid tap-grid-3">
          {ENTITY_TYPES.map((entity) => (
            <label key={entity} className="tap-card">
              <input
                type="radio"
                name="entity"
                value={entity}
                checked={form.entity === entity}
                onChange={() => set("entity", entity)}
              />
              <span className="tap-title">{t(`start.entity.${entity}`)}</span>
              <span className="tap-hint">{entityHint(entity, form.country, t)}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="tap-group">
        <legend>
          {t("start.q.sells")} <span className="muted small">{t("start.q.sells.hint")}</span>
        </legend>
        <div className="tap-grid tap-grid-4">
          {PRODUCT_CATEGORIES.map((item) => (
            <label key={item} className="tap-card">
              <input
                type="checkbox"
                checked={form.sells.includes(item)}
                onChange={() => toggleSell(item)}
              />
              <span className="tap-title">{t(`start.sells.${item}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="tap-group">
        <legend>{t("start.q.tax")}</legend>
        <div className="tap-grid tap-grid-3">
          {TAX_CHOICES.map((choice) => (
            <label key={choice} className="tap-card">
              <input
                type="radio"
                name="tax"
                value={choice}
                checked={form.tax === choice}
                onChange={() => set("tax", choice)}
              />
              <span className="tap-title">{t(`start.tax.${choice}`)}</span>
              <span className="tap-hint">{t(`start.tax.${choice}.hint`)}</span>
            </label>
          ))}
        </div>
        <details className="tax-explainer-toggle">
          <summary>{t("start.tax.explain.link")}</summary>
          <TaxExplainer />
        </details>
      </fieldset>

      <details className="finetune">
        <summary>{t("start.finetune")}</summary>
        <div className="finetune-grid">
          <div className="field">
            <label htmlFor="start-price">{t("start.price")}</label>
            <input
              id="start-price"
              className="input"
              inputMode="decimal"
              value={form.price}
              onChange={(e) => set("price", e.target.value)}
              aria-invalid={priceToMinor(form.price) === null || undefined}
            />
          </div>
          <div className="field">
            <label htmlFor="start-currency">{t("start.currency")}</label>
            <select
              id="start-currency"
              className="input"
              value={form.currency}
              onChange={(e) => set("currency", e.target.value)}
            >
              {CURRENCIES.map((c) => (
                <option key={c} value={c}>
                  {c.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
          <fieldset className="field inline-group">
            <legend>{t("start.billing")}</legend>
            {BILLINGS.map((b) => (
              <label key={b} className="inline-choice">
                <input
                  type="radio"
                  name="billing"
                  checked={form.billing === b}
                  onChange={() => set("billing", b)}
                />
                {t(`start.billing.${b}`)}
              </label>
            ))}
          </fieldset>
          <div className="field">
            <label htmlFor="start-monthly-sales">{t("start.monthly_sales")}</label>
            <select
              id="start-monthly-sales"
              className="input"
              value={form.monthlySales}
              onChange={(e) => set("monthlySales", e.target.value as MonthlySales | "")}
            >
              <option value="">{t("start.monthly_sales.unknown")}</option>
              {MONTHLY_SALES.map((m) => (
                <option key={m} value={m}>
                  {t(`start.monthly_sales.${m}`)}
                </option>
              ))}
            </select>
          </div>
          <fieldset className="field inline-group">
            <legend>{t("start.buyers")}</legend>
            {BUYERS.map((b) => (
              <label key={b} className="inline-choice">
                <input
                  type="radio"
                  name="buyers"
                  checked={form.buyers === b}
                  onChange={() => set("buyers", b)}
                />
                {t(`start.buyers.${b}`)}
              </label>
            ))}
          </fieldset>
          <div className="field">
            <label className="inline-choice">
              <input
                type="checkbox"
                checked={form.licenseKeys}
                onChange={(e) => set("licenseKeys", e.target.checked)}
              />
              {t("start.license_keys")}
            </label>
          </div>
        </div>
      </details>

      <div className="start-actions">
        <button className="btn btn-primary" type="submit" disabled={busy}>
          {busy ? t("start.running") : t("start.run")}
        </button>
        <p className="muted small">{t("start.privacy")}</p>
      </div>
    </form>
  );
}
