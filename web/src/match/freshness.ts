// Mirror of sdk/merqli/match/freshness.py. ``today`` is an input so tests are deterministic.

export const STALE_AFTER_DAYS = 120;

const DAY_MS = 86_400_000;

function utcDay(iso: string): number {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return Date.UTC(y, m - 1, d);
}

export function daysSince(verifiedAt: string, today: Date = new Date()): number {
  const todayDay = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  return Math.round((todayDay - utcDay(verifiedAt)) / DAY_MS);
}

/** Exactly 120 days is still fresh; the warning starts on day 121. */
export function isStale(verifiedAt: string, today: Date = new Date()): boolean {
  return daysSince(verifiedAt, today) > STALE_AFTER_DAYS;
}
