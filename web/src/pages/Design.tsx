import { useI18n } from "../i18n/I18nProvider";

const COLORS = [
  "brand-teal",
  "brand-ink",
  "brand-paper",
  "brand-white",
  "bg",
  "surface",
  "surface-2",
  "text",
  "text-muted",
  "border",
  "accent",
  "accent-soft",
  "success",
  "warning",
  "danger",
] as const;

const SIZES = [12, 14, 16, 18, 22, 28, 40, 56] as const;
const SPACES = [1, 2, 3, 4, 5, 6, 7, 8, 9] as const;
const SPACE_PX = [4, 8, 12, 16, 24, 32, 48, 64, 96];

/** Living style guide: what you see here is what the tokens in styles/tokens.css produce. */
export function Design() {
  const { t } = useI18n();
  return (
    <>
      <div className="page-head">
        <h1>{t("design.title")}</h1>
        <p className="lead">{t("design.lead")}</p>
      </div>

      <section className="section">
        <h2>{t("design.type")}</h2>
        {SIZES.map((s) => (
          <div className="type-row" key={s}>
            <code>{s}px</code>
            <span style={{ fontSize: `var(--fs-${s})`, lineHeight: 1.2 }}>
              {t("design.type.sample")}
            </span>
          </div>
        ))}
      </section>

      <section className="section">
        <h2>{t("design.color")}</h2>
        <div className="swatches">
          {COLORS.map((c) => (
            <div className="swatch" key={c}>
              <div className="swatch-chip" style={{ background: `var(--${c})` }} />
              <div className="swatch-label">
                {c}
                <code>--{c}</code>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <h2>{t("design.spacing")}</h2>
        {SPACES.map((s, i) => (
          <div className="space-row" key={s}>
            <code>
              --space-{s} · {SPACE_PX[i]}px
            </code>
            <div className="space-bar" style={{ width: `var(--space-${s})` }} />
          </div>
        ))}
      </section>

      <section className="section">
        <h2>{t("design.components")}</h2>
        <div className="row" style={{ marginBottom: "var(--space-4)" }}>
          <button className="btn btn-primary" type="button">
            {t("design.button.primary")}
          </button>
          <button className="btn btn-secondary" type="button">
            {t("design.button.secondary")}
          </button>
        </div>
        <div className="row">
          <span className="badge badge-success">{t("design.badge.verified")}</span>
          <span className="badge badge-warning">{t("design.badge.stale")}</span>
          <span className="badge badge-neutral">{t("design.badge.estimate")}</span>
        </div>
      </section>
    </>
  );
}
