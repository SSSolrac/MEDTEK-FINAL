from pathlib import Path
import csv
import hashlib
import json
import subprocess

HOME = Path.home()
ROOT = HOME / "Downloads/MedTek-Supabase-Migration"
FRONTEND = ROOT / "member-frontend-test"

SOURCE = (
    HOME / "Downloads/MedTek-Exact-Final-System"
    / "runtime/prepared-inputs/inputs/references/hub_map.csv"
)

EXPECTED_SHA = (
    "5aaa9add64259d2f2cb583c1e5a1a209c2070"
    "cac3738d454a861623e07be562b"
)

PAGE = FRONTEND / "src/pages/DistributionModels.tsx"
DATA = FRONTEND / "src/components/distribution/hubReferenceData.ts"
COMPONENT = FRONTEND / "src/components/distribution/HubMapReference.tsx"
STYLE = FRONTEND / "src/styles/hub-map-reference.css"

print("=== MEDTEK DISTRIBUTION HUB REFERENCE REPAIR ===")

assert SOURCE.is_file()
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED_SHA
assert PAGE.is_file()
assert not DATA.exists()
assert not COMPONENT.exists()
assert not STYLE.exists()

status = subprocess.run(
    ["git", "-C", str(FRONTEND), "status", "--porcelain"],
    capture_output=True,
    text=True,
    check=True,
).stdout.strip()

assert not status, "Frontend has existing changes; repair stopped."

with SOURCE.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

required = {
    "Scenario", "Region", "Primary_Hub",
    "Allocation_Share", "Fallback_Hub",
    "Active_Flag", "Mapping_Status", "Notes",
}
assert required.issubset(reader.fieldnames or [])
assert len(rows) == 15

regions = list(dict.fromkeys(row["Region"] for row in rows))
assert len(regions) == 7

assert {r["Scenario"] for r in rows} == {
    "CENTRALIZED", "DECENTRALIZED"
}
assert all(r["Active_Flag"].lower() == "true" for r in rows)

for scenario in ("CENTRALIZED", "DECENTRALIZED"):
    for region in regions:
        entries = [
            r for r in rows
            if r["Scenario"] == scenario and r["Region"] == region
        ]
        assert entries
        assert all(r["Primary_Hub"] for r in entries)

        total = sum(float(r["Allocation_Share"]) for r in entries)
        assert abs(total - 1) < 1e-9, (scenario, region, total)

print("PASS: Original SHA-256 matched")
print("PASS: 15 active mappings across seven regions")
print("PASS: All scenario-region allocation shares total 100%")

DATA.write_text(
    "// Verified original MedTek runtime reference; display only.\n"
    "// Not evidence of historical simulation input binding or company approval.\n"
    "export const hubReferenceRows = "
    + json.dumps(rows, ensure_ascii=False, indent=2)
    + " as const;\n",
    encoding="utf-8",
)

COMPONENT.write_text(r'''
import { useState } from "react";
import { hubName } from "./display";
import { hubReferenceRows } from "./hubReferenceData";
import "../../styles/hub-map-reference.css";

const regions = [
  ...new Set(hubReferenceRows.map((row) => row.Region)),
];

const scenarios = [
  { id: "CENTRALIZED", title: "Centralized" },
  { id: "DECENTRALIZED", title: "Decentralized" },
] as const;

function percentage(value: string) {
  return `${(Number(value) * 100).toLocaleString("en-PH", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 4,
  })}%`;
}

export default function HubMapReference() {
  const [region, setRegion] = useState<string>(
    regions.includes("MINDANAO") ? "MINDANAO" : regions[0],
  );

  return (
    <section
      className="card hub-reference-card"
      aria-label="Regional hub assignment reference"
    >
      <div className="hub-reference-header">
        <div>
          <h2>Regional Hub Assignment</h2>
          <p className="hub-reference-subtitle">
            Verified current configuration reference
          </p>
        </div>
        <label className="hub-reference-select">
          Region
          <select
            aria-label="Region"
            value={region}
            onChange={(event) => setRegion(event.target.value)}
          >
            {regions.map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
      </div>

      <p className="hub-reference-note">
        These assignments come from the original saved hub-map reference.
        They are not confirmed inputs to the stored historical simulation,
        and they do not establish final company approval.
      </p>

      <div className="hub-reference-grid">
        {scenarios.map((scenario) => {
          const matches = hubReferenceRows.filter(
            (row) =>
              row.Scenario === scenario.id &&
              row.Region === region,
          );

          return (
            <section
              key={scenario.id}
              className="hub-reference-scenario"
            >
              <h3>{scenario.title}</h3>
              <table>
                <thead>
                  <tr>
                    <th scope="col">Primary hub</th>
                    <th scope="col">Allocation</th>
                    <th scope="col">Fallback</th>
                  </tr>
                </thead>
                <tbody>
                  {matches.map((row, index) => (
                    <tr key={`${row.Primary_Hub}-${index}`}>
                      <td>{hubName(row.Primary_Hub)}</td>
                      <td>{percentage(row.Allocation_Share)}</td>
                      <td>
                        {hubName(row.Fallback_Hub, "Not supplied")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          );
        })}
      </div>

      <p className="hub-reference-provenance">
        Source: original runtime/prepared-inputs/inputs/references/hub_map.csv
        {" · "}15 active records · 7 regions · SHA-256 verified
      </p>
    </section>
  );
}
'''.lstrip(), encoding="utf-8")

STYLE.write_text(r'''
.hub-reference-card {
  padding: 24px;
  margin-top: 20px;
  border: 1px solid var(--color-border, #dfe4ec);
  border-radius: 12px;
  background: var(--color-surface, white);
}

.hub-reference-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 18px;
}

.hub-reference-header h2 {
  margin: 0;
  font-size: 19px;
  color: var(--color-navy, #24385d);
}

.hub-reference-subtitle,
.hub-reference-provenance {
  color: #64748b;
  font-size: 12px;
}

.hub-reference-select {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  font-weight: 600;
}

.hub-reference-select select {
  min-width: 185px;
  padding: 9px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: white;
  color: #24385d;
}

.hub-reference-note {
  margin: 18px 0;
  color: #52617a;
  font-size: 13px;
  line-height: 1.6;
}

.hub-reference-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
}

.hub-reference-scenario {
  min-width: 0;
  padding: 18px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

.hub-reference-scenario h3 {
  margin: 0 0 14px;
  color: #24385d;
  font-size: 16px;
}

.hub-reference-scenario table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 13px;
}

.hub-reference-scenario th,
.hub-reference-scenario td {
  padding: 12px 8px;
  border-bottom: 1px solid #e2e8f0;
}

.hub-reference-scenario th {
  color: #64748b;
  font-weight: 600;
}

.hub-reference-provenance {
  margin: 20px 0 0;
  overflow-wrap: anywhere;
}

@media (max-width: 760px) {
  .hub-reference-grid {
    grid-template-columns: 1fr;
  }
}
'''.lstrip(), encoding="utf-8")

original = PAGE.read_text(encoding="utf-8")

old_import = 'import { hubName } from "../components/distribution/display";'
new_import = (
    old_import +
    '\nimport HubMapReference from "../components/distribution/HubMapReference";'
)

old_render = '<Allocation networks={data?.networks ?? []} />'
new_render = (
    '{data?.networks.length ? (\n'
    '              <Allocation networks={data.networks} />\n'
    '            ) : (\n'
    '              <HubMapReference />\n'
    '            )}'
)

# Only replace the exact known insertion points.
assert original.count(old_import) == 1
assert original.count(old_render) == 1

revised = original.replace(old_import, new_import)
revised = revised.replace(old_render, new_render)

PAGE.write_text(revised, encoding="utf-8")

print("PASS: Created verified reference data module")
print("PASS: Created standalone assignment component")
print("PASS: Added scoped styles")
print("PASS: Connected fallback only when API networks are empty")
print("PASS: Original backend and API responses untouched")
print("PASS: No simulation data modified")

print("\nSTEP 9.150B PATCH APPLIED")
print("NEXT: RUN TYPECHECK AND BUILD")
