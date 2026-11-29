// City-name presentation only. Keep source hub IDs and assignment records intact.
const cityNames: Record<string, string> = {
  MANILA: "Manila",
  CEBU: "Cebu",
  CDO: "Cagayan de Oro",
  DAVAO: "Davao",
};
export function hubName(
  value: string | null | undefined,
  missing = "Hub unavailable",
) {
  return value?.trim()
    ? (cityNames[value.trim().toUpperCase()] ?? value)
    : missing;
}
