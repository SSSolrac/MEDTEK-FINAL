// Presentation-only projection of the existing saved-package reference manifest.
import { stagingFeaturesEnabled, stagingUnavailableMessage } from "../../services/stagingAvailability";
const env = (import.meta as ImportMeta & { env: Record<string, string> }).env;
export const referenceGroups = [
  {
    name: "Product master & units",
    scope: "Product records and base-unit mappings",
    roles: ["master", "base_uom_evidence"],
  },
  {
    name: "Logistics rates",
    scope: "Inbound charges and freight rate tables",
    roles: ["inbound", "two_go_rates"],
  },
  {
    name: "Route & location tables",
    scope: "Route parameters, land locations and port mappings",
    roles: ["routes", "two_go_land_map", "two_go_port_map"],
  },
  {
    name: "Lead-time tables",
    scope: "Movement classes, transport modes and lead-time ranges",
    roles: ["lead_times"],
  },
  {
    name: "Regional demand shares",
    scope: "Product quantities and observed customer-region shares",
    roles: ["shares"],
  },
  {
    name: "Regional hub assignments",
    scope: "Primary hubs, allocation shares and fallback hubs",
    roles: ["hub_map"],
  },
  {
    name: "Shipping weights & dimensions",
    scope: "Product shipping weights and normalization evidence",
    roles: ["shipping_weights"],
  },
  {
    name: "Hub operating costs",
    scope: "Hub-level operating cost components",
    roles: ["operating_costs"],
  },
  {
    name: "Inventory & hub policies",
    scope: "Inventory and regional-hub policy references",
    roles: ["policy", "satellite_policy"],
  },
];
export type ReferencePackage = {
  package_id: string;
  references: Record<string, string>;
};
export async function loadSourceReferences(): Promise<ReferencePackage[]> {
  if (!stagingFeaturesEnabled) throw new Error(stagingUnavailableMessage);
  const url =
    env.VITE_REVISED_FORECAST_API_URL ||
    "/staging-api/api/staging/v1/forecast-scenarios";
  const response = await fetch(url, {
    headers: { Accept: "application/json" },
    credentials: "include",
    signal: AbortSignal.timeout(30000),
  });
  if (!response.ok) throw new Error("Source reference catalog unavailable.");
  const data: unknown = await response.json();
  if (!Array.isArray(data))
    throw new Error("Source reference catalog unavailable.");
  return data
    .filter(
      (item): item is ReferencePackage =>
        !!item &&
        typeof item === "object" &&
        typeof item.package_id === "string" &&
        item.references &&
        typeof item.references === "object",
    )
    .map((item) => ({
      ...item,
      references: Object.fromEntries(
        Object.entries(item.references).filter(
          ([, hash]) =>
            typeof hash === "string" && /^[a-f0-9]{64}$/i.test(hash),
        ),
      ),
    }));
}
