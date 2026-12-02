import { useState } from "react";
import { regionName } from "./display";
import { hubReferenceRows } from "./hubReferenceData";
import {
  HubAllocationTable,
  RegionalHubAssignment,
} from "./RegionalHubAssignment";

const referenceEvidence = `data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(hubReferenceRows, null, 2))}`;

const regions = [...new Set(hubReferenceRows.map((row) => row.Region))];
const scenarios = [
  { id: "CENTRALIZED", title: "Centralized" },
  { id: "DECENTRALIZED", title: "Decentralized" },
] as const;

export default function HubMapReference() {
  const [region, setRegion] = useState<string>(
    regions.includes("MINDANAO") ? "MINDANAO" : regions[0],
  );

  return (
    <RegionalHubAssignment
      evidenceLink={
        <a
          href={referenceEvidence}
          download="medtek-hub-allocation-reference.json"
        >
          Evidence
        </a>
      }
      selector={
        <label className="distribution-region-selector">
          Region
          <select
            aria-label="Region"
            value={region}
            onChange={(event) => setRegion(event.target.value)}
          >
            {regions.map((item) => (
              <option key={item} value={item}>
                {regionName(item)}
              </option>
            ))}
          </select>
        </label>
      }
    >
      {scenarios.map(({ id, title }) => (
        <HubAllocationTable
          key={id}
          scenario={title}
          rows={hubReferenceRows
            .filter((row) => row.Scenario === id && row.Region === region)
            .map((row) => ({
              hub: row.Primary_Hub,
              share: Number(row.Allocation_Share),
              fallbackHub: row.Fallback_Hub,
            }))}
        />
      ))}
    </RegionalHubAssignment>
  );
}
