import { Card, PageHeader, State } from "../components/ui";
import { assumptionsService } from "../services/api";
import { useResource } from "../services/state";
export default function DataAssumptions() {
  const r = useResource(() => assumptionsService.get());
  return (
    <>
      <PageHeader eyebrow="SUPPORT" title="Data & Assumptions" />
      {r.loading || r.error || !r.data ? (
        <State
          loading={r.loading}
          error={r.error}
          retry={r.retry}
          empty="No data sources or assumptions supplied"
        />
      ) : (
        <>
          <Card title="Data sources">
            <div className="sources">
              {!r.data.sources.length && (
                <p className="muted">No data sources available.</p>
              )}
              {r.data.sources.map((s) => (
                <div key={s.name}>
                  <h3>{s.name}</h3>
                  <span>{s.status}</span>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Simulation assumptions">
            {r.data.assumptions.length ? (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Parameter",
                        "Value",
                        "Unit",
                        "Scenario",
                        "Source / Basis",
                        "Status",
                      ].map((h) => (
                        <th key={h}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {r.data.assumptions.map((a) => (
                      <tr key={a.parameter}>
                        <th>{a.parameter}</th>
                        <td>{a.value}</td>
                        <td>{a.unit}</td>
                        <td>{a.scenario}</td>
                        <td>{a.source}</td>
                        <td>{a.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <State empty="No assumptions supplied" />
            )}
          </Card>
        </>
      )}
    </>
  );
}
