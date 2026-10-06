// Test-only historical evidence, unrelated to production quantities.
export function analyticsResponse({ multiplier = 1 } = {}) {
  const monthly = Array.from({ length: 60 }, (_, index) => ({
    period: `${2021 + Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`,
    sales: (index + 1) * 1.25 * multiplier,
    recordCount: 2,
    sourceRecordCount: 3,
  }));
  const total = monthly.reduce((sum, row) => sum + row.sales, 0);
  return {
    period: { from: "2021-01-01", to: "2025-12-31" },
    scope:
      "Eligible cleaned historical sales records across all product groups.",
    quantityBasis: "Base-UOM units from invoice_item_quantity_uom_item_base.",
    regionField: "region_(sales)",
    categoryField: "subcategory",
    monthly,
    regions: [
      { name: "NCR", units: total - 19 * multiplier, recordCount: 118 },
      { name: "INTERCO", units: 12 * multiplier, recordCount: 1 },
      { name: "Unspecified", units: 7 * multiplier, recordCount: 1 },
    ],
    products: [
      { name: "Consumable", units: total - 9 * multiplier, recordCount: 119 },
      { name: "Unclassified", units: 9 * multiplier, recordCount: 1 },
    ],
    quality: {
      coveredPeriod: { from: "2021-01-01", to: "2025-12-31" },
      coveredMonths: 60,
      expectedMonths: 60,
      missingMonths: [],
      recordCount: 120,
      sourceRecordCount: 180,
      excludedRecordCount: 60,
      totalUnits: total,
      missingRegionRows: 1,
      intercoRows: 1,
      unclassifiedCategoryRows: 1,
      notes: [
        "Invoice dates define historical months.",
        "Missing regions stay Unspecified; INTERCO remains separate.",
        "Missing categories stay Unclassified.",
      ],
    },
    availability: {
      monthly: { status: "READY", reason: null },
      regions: { status: "READY", reason: null },
      products: { status: "READY", reason: null },
    },
    sources: Array.from({ length: 5 }, (_, index) => ({
      name: `Sales_MODEL_READY_${2021 + index}.xlsx`,
      periodFrom: `${2021 + index}-01-01`,
      periodTo: `${2021 + index}-12-31`,
      sourceRecordCount: 36,
      eligibleRecordCount: 24,
    })),
  };
}
export function unavailableAnalytics() {
  const data = analyticsResponse();
  data.monthly = [];
  data.regions = [];
  data.products = [];
  for (const key of [
    "coveredPeriod",
    "coveredMonths",
    "missingMonths",
    "recordCount",
    "sourceRecordCount",
    "excludedRecordCount",
    "totalUnits",
    "missingRegionRows",
    "intercoRows",
    "unclassifiedCategoryRows",
  ])
    data.quality[key] = null;
  data.quality.notes = ["Historical workbook coverage is not supplied."];
  for (const key of ["monthly", "regions", "products"])
    data.availability[key] = {
      status: "NOT_READY",
      reason: "Historical workbook coverage is not supplied.",
    };
  data.sources = data.sources.map((source) => ({
    ...source,
    periodFrom: null,
    periodTo: null,
    sourceRecordCount: null,
    eligibleRecordCount: null,
  }));
  return data;
}
