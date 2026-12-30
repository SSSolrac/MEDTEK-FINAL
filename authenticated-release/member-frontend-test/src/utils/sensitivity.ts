/** Signed score difference in points, with invalid scores left unavailable. */
export function scoreDifference(centralized: number, decentralized: number): number | null {
  if (![centralized, decentralized].every(n => Number.isFinite(n) && n >= 0 && n <= 100)) return null;
  return decentralized - centralized;
}
