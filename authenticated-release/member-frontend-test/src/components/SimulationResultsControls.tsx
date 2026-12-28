import {
  ArrowRight,
  CalendarDays,
  ChevronDown,
  Download,
  Layers3,
  PackageCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { downloadResearchEvidence } from "../services/researchEvaluation";
import type { ResearchAdvisoryResponse } from "../services/api";
import type { Comparison } from "../types";
import { isAvailable, whole } from "../utils/format";
import { simulationResultsCsv } from "../utils/simulationPresentation";
import { Card } from "./ui";

export function SimulationSummary({
  horizon,
  products,
  replications,
  paired = false,
}: {
  horizon?: unknown;
  products?: number | null;
  replications?: number;
  paired?: boolean;
}) {
  const items = [
    {
      label: "Simulation Horizon",
      value: isAvailable(horizon) ? `${horizon} days` : "Not available",
      Icon: CalendarDays,
    },
    {
      label: "Evaluated Products",
      value: isAvailable(products) ? whole(products) : "Not available",
      description: "Fixed simulation workload",
      Icon: PackageCheck,
    },
    {
      label: paired ? "Independent replications" : "Replications",
      value: isAvailable(replications) ? whole(replications) : paired ? "Unverified" : "Not available",
      Icon: Layers3,
    },
  ];
  return (
    <Card className="simulation-summary">
      <dl>
        {items.map(({ label, value, description, Icon }) => (
          <div key={label}>
            <Icon size={18} strokeWidth={1.7} aria-hidden="true" />
            <dt>{label}</dt>
            <dd title={description}>
              {value}
              {description && (
                <span className="simulation-measurement-basis">. {description}.</span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function download(content: string, filename: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  try {
    link.click();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

function closeExport(button: HTMLButtonElement) {
  const disclosure = button.closest("details");
  if (!disclosure) return;
  disclosure.querySelector("summary")?.focus();
  disclosure.open = false;
}

export function SimulationResultsActions({
  comparison,
  evidence,
}: {
  comparison: Comparison;
  evidence?: ResearchAdvisoryResponse;
}) {
  return (
    <div className="simulation-heading-actions">
      <details
        className="simulation-export"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget))
            event.currentTarget.open = false;
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape" && event.currentTarget.open) {
            event.currentTarget.open = false;
            event.currentTarget.querySelector("summary")?.focus();
          }
        }}
      >
        <summary className="secondary">
          <Download size={14} aria-hidden="true" />
          Export Results
          <ChevronDown size={13} aria-hidden="true" />
        </summary>
        <div className="simulation-export-options">
          <button
            type="button"
            onClick={(event) => {
              download(
                simulationResultsCsv(comparison, evidence),
                "medtek-simulation-results.csv",
                "text/csv;charset=utf-8",
              );
              closeExport(event.currentTarget);
            }}
          >
            Simulation Results (.csv)
          </button>
          <button
            type="button"
            onClick={(event) => {
              if (evidence) downloadResearchEvidence(evidence);
              else
                download(
                  JSON.stringify(comparison, null, 2) + "\n",
                  "medtek-stored-simulation-results.json",
                  "application/json",
                );
              closeExport(event.currentTarget);
            }}
          >
            Detailed Evidence (.json)
          </button>
        </div>
      </details>
      <Link className="primary" to="/comparison">
        Compare Scenarios <ArrowRight size={16} aria-hidden="true" />
      </Link>
    </div>
  );
}
