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

const regionNames = new Map([
  ["NCR", "NCR"],
  ["CENTRAL LUZON", "Central Luzon"],
  ["NORTH LUZON", "North Luzon"],
  ["SOUTH LUZON", "South Luzon"],
  ["NORTH VISAYAS", "North Visayas"],
  ["SOUTH VISAYAS", "South Visayas"],
  ["MINDANAO", "Mindanao"],
]);

export function regionName(value: string | null | undefined) {
  return value?.trim()
    ? (regionNames.get(value.trim().toUpperCase()) ?? value)
    : "Not Available";
}
