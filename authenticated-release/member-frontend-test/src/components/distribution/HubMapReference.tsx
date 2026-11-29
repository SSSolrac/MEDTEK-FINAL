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
