// Local names for the business forms, shown as examples under the entity cards. These are proper
// names of legal forms, not translatable copy.
export const SOLE_TRADER: Record<string, string> = {
  PL: "JDG",
  NO: "ENK",
  GB: "sole trader",
  DE: "Einzelunternehmen",
  US: "sole proprietorship",
  SE: "enskild firma",
  DK: "enkeltmandsvirksomhed",
};
export const COMPANY: Record<string, string> = {
  PL: "sp. z o.o.",
  NO: "AS",
  GB: "Ltd",
  DE: "GmbH",
  US: "LLC / Inc",
  SE: "AB",
  DK: "ApS",
};

import { COUNTRY_CODES } from "./countries";

/** Suggest the country from the browser language ("nb-NO" gives NO). Never sent anywhere. */
export function suggestCountry(): string {
  try {
    const region = new Intl.Locale(navigator.language).maximize().region;
    return region && COUNTRY_CODES.includes(region) ? region : "";
  } catch {
    return "";
  }
}
