// Progress through a guide, kept in the browser only (localStorage, one key per provider).
// Nothing is sent anywhere and no cookie is set. Pure functions plus an injected Storage, so
// tests use a fake one.
import { STEP_IDS, type StepId } from "./model.ts";

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export const progressKey = (providerId: string) => `merqli.guide.${providerId}`;

export function loadProgress(storage: StorageLike | null, providerId: string): StepId[] {
  try {
    const raw = storage?.getItem(progressKey(providerId));
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return STEP_IDS.filter((id) => parsed.includes(id));
  } catch {
    return [];
  }
}

export function saveProgress(storage: StorageLike | null, providerId: string, done: StepId[]): void {
  try {
    if (!storage) return;
    if (done.length === 0) storage.removeItem(progressKey(providerId));
    else storage.setItem(progressKey(providerId), JSON.stringify(done));
  } catch {
    /* storage unavailable (private mode): progress lasts until the page closes */
  }
}

export function toggleStep(done: StepId[], id: StepId): StepId[] {
  return STEP_IDS.filter((s) => (s === id ? !done.includes(s) : done.includes(s)));
}

/** The first step that is not done, as a 1-based number; the total when all are done. */
export function currentStep(done: StepId[]): number {
  const next = STEP_IDS.findIndex((id) => !done.includes(id));
  return next === -1 ? STEP_IDS.length : next + 1;
}
