/** Providers that have a step-by-step guide, in the order they appear on the overview. */
export const GUIDE_PROVIDERS = ["dodo", "paddle", "polar", "creem", "freemius", "stripe"] as const;
export type GuideProvider = (typeof GUIDE_PROVIDERS)[number];

export const isGuideProvider = (id: string | undefined): id is GuideProvider =>
  id !== undefined && (GUIDE_PROVIDERS as readonly string[]).includes(id);
