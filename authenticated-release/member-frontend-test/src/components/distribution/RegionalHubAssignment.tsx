import type { ReactNode } from "react";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import type { Scenario } from "../../types";
import { isAvailable } from "../../utils/format";
import { Card } from "../ui";
import { hubName } from "./display";

type Allocation = {
  hub: string | null;
  share: number | null;
  fallbackHub: string | null;
};

const percentage = new Intl.NumberFormat("en-PH", {
  style: "percent",
  maximumFractionDigits: 2,
});

export function HubAllocationTable({
  scenario,
  rows,
  notice,
}: {
  scenario: Scenario;
  rows: readonly Allocation[];
  notice?: string;
}) {
  return (
    <section
      className={`distribution-coverage-group ${scenario.toLowerCase()}`}
    >
      <h3>{scenario}</h3>
      {rows.length ? (
        <table
          className="distribution-assignment-table"
          aria-label={`${scenario} regional hub assignments`}
        >
          <thead>
            <tr>
              <th scope="col">Primary Hub</th>
              <th scope="col">Allocation</th>
              <th scope="col">Fallback Hub</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ hub, share, fallbackHub }, index) => (
              <tr key={index}>
                <th scope="row">{hubName(hub, "Not Available")}</th>
                <td>
                  <div className="distribution-share-value">
                    {isAvailable(share) && share >= 0 && share <= 1 && (
                      <span
                        className="distribution-share-track"
                        aria-hidden="true"
                      >
                        <span style={{ width: `${share * 100}%` }} />
                      </span>
                    )}
                    <span
                      title={isAvailable(share) ? `${share * 100}%` : undefined}
                    >
                      {isAvailable(share)
                        ? percentage.format(share)
                        : "Not Available"}
                    </span>
                  </div>
                </td>
                <td>{hubName(fallbackHub, "Not Available")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="muted distribution-allocation-notice">
          Allocation unavailable for this region.
        </p>
      )}
      {notice && (
        <p className="muted distribution-allocation-notice">{notice}</p>
      )}
    </section>
  );
}

export function RegionalHubAssignment({
  selector,
  children,
  evidenceLink = <Link to="/data-management">Evidence</Link>,
  verified = false,
}: {
  selector: ReactNode;
  children: ReactNode;
  evidenceLink?: ReactNode;
  verified?: boolean;
}) {
  return (
    <Card className="distribution-coverage">
      <div className="distribution-allocation-heading">
        <div>
          <h2>Regional Hub Assignment</h2>
          <span className="distribution-evidence-label">
            {verified
              ? "Stored Hub Allocation"
              : "Reference Hub Allocation · Simulation use unverified"}
          </span>
          <span className="distribution-evidence-link">{evidenceLink}</span>
        </div>
        {selector}
      </div>
      <div className="distribution-coverage-grid">{children}</div>
      <footer className="distribution-allocation-footer">
        <Link className="primary" to="/simulation">
          View Simulation <ArrowRight size={15} aria-hidden="true" />
        </Link>
      </footer>
    </Card>
  );
}
