import { Card, PageHeader, State } from "../components/ui";
import { SimpleBars } from "../components/charts";
import { analyticsService } from "../services/api";
import { useResource } from "../services/state";
import { whole } from "../utils/format";
export default function HistoricalAnalytics() {
  const r = useResource(() => analyticsService.get());
  return (
    <>
      <PageHeader eyebrow="SUPPORT" title="Historical Analytics" />
      {r.loading || r.error || !r.data || !r.data.monthly.length ? (
        <State
          loading={r.loading}
          error={r.error}
          retry={r.retry}
          empty="Historical records are unavailable"
        />
      ) : (
        <>
          <div className="context-line">
            <span>
              REFERENCE PERIOD <strong>{r.data.period}</strong>
            </span>
            <span>{r.data.scope}</span>
          </div>
          <Card
            title="Monthly sales volume"
            subtitle="Historical sales in units · supporting context"
          >
            <SimpleBars
              data={r.data.monthly.map((m) => ({
                name: m.period,
                units: m.sales,
              }))}
            />
          </Card>
          <div className="grid">
            <Card
              title="Demand by location"
              subtitle="Units across the historical reference period"
            >
              <SimpleBars data={r.data.regions} />
            </Card>
            <Card
              title="Sales by product category"
              subtitle="Understand the composition of historical demand."
            >
              <table>
                <thead>
                  <tr>
                    <th>Product category</th>
                    <th className="numeric">Units</th>
                  </tr>
                </thead>
                <tbody>
                  {!r.data.products.length && (
                    <tr>
                      <td colSpan={2}>No data available</td>
                    </tr>
                  )}
                  {r.data.products.map((p) => (
                    <tr key={p.name}>
                      <th>{p.name}</th>
                      <td className="numeric">{whole(p.units)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
        </>
      )}
    </>
  );
}
