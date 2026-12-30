import { useState, type FormEvent } from "react";
import { request } from "../services/http";
import type { Forecast } from "../types";

type Trace = {
  matches: {
    product: string; period: string; sourceQuantity: string; quantity: string;
    regionalShare: string; exact: boolean; sourceWeeks: number;
    firstWeek: string; lastWeek: string; finalModel: string;
    unit?: string | null; category?: string; categoryStatus?: string; name?: string | null;
  }[];
  matchCount: number; truncated: boolean; forecastSha256: string; selectionSha256: string;
  regionalSharesSha256: string | null; scopeNote: string;
};

export default function ForecastTraceSearch({ filters, category = "", unit = "" }: {
  filters: Forecast["filters"]; category?: string; unit?: string;
}) {
  const [quantity, setQuantity] = useState("329");
  const [view, setView] = useState("weekly");
  const [precision, setPrecision] = useState("0");
  const [useCategory, setUseCategory] = useState(false);
  const [useUnit, setUseUnit] = useState(false);
  const [result, setResult] = useState<Trace>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setResult(undefined);
    try {
      const query = new URLSearchParams({ ...filters, quantity, view, precision,
        category: useCategory ? category : "", unit: useUnit ? unit : "" });
      setResult(await request<Trace>("/forecast-trace?" + query));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Trace search failed.");
    } finally {
      setBusy(false);
    }
  }

  return <details className="forecast-scope-label">
    <summary>Trace a displayed quantity</summary>
    <p>Search individual SKU periods in the applied product, region and year.
      Optionally include the displayed category and base-unit filters. Month and year totals
      use the start date of each saved week. Regional values use historical shares.</p>
    <form onSubmit={search}>
      <label>Quantity <input required inputMode="decimal" value={quantity} maxLength={19}
        onChange={e => setQuantity(e.target.value)} /></label>{" "}
      <label>Period view <select value={view} onChange={e => setView(e.target.value)}>
        <option value="weekly">Weekly</option><option value="monthly">Monthly</option>
        <option value="annual">Annual</option>
      </select></label>{" "}
      <label>Displayed decimals <select value={precision} onChange={e => setPrecision(e.target.value)}>
        {[0, 1, 2, 3].map(n => <option key={n} value={n}>{n}</option>)}
      </select></label>{" "}
      {category && <label><input type="checkbox" checked={useCategory} onChange={e => setUseCategory(e.target.checked)} /> Apply displayed category</label>}{" "}
      {unit && <label><input type="checkbox" checked={useUnit} onChange={e => setUseUnit(e.target.checked)} /> Apply displayed unit</label>}{" "}
      <button type="submit" className="secondary" disabled={busy}>{busy ? "Searching…" : "Search source"}</button>
    </form>
    {error && <p role="alert">{error} Check the quantity and displayed decimals.</p>}
    {result && <div aria-live="polite">
      <p>{result.matchCount} matching SKU periods. {result.truncated && "Showing the first 100."}
        {" "}Rounded matches are candidates, not proof of the original screenshot.</p>
      {!!result.matches.length && <div style={{ overflowX: "auto" }}><table>
        <thead><tr><th>SKU</th><th>Category</th><th>Unit</th><th>Period</th><th>Quantity</th><th>Match</th><th>Source weeks</th><th>Model</th></tr></thead>
        <tbody>{result.matches.map(row => <tr key={row.product + ":" + row.period}>
          <td>{row.product}{row.name && <><br />{row.name}</>}</td><td>{row.category || "Unavailable"}{row.categoryStatus && ` (${row.categoryStatus})`}</td>
          <td>{row.unit || "Unresolved"}</td><td>{row.period}</td><td>{row.quantity}</td>
          <td>{row.exact ? "Exact" : "Rounded"}</td>
          <td>{row.firstWeek} to {row.lastWeek} ({row.sourceWeeks})</td><td>{row.finalModel}</td>
        </tr>)}</tbody>
      </table></div>}
      <p>Forecast SHA-256: {result.forecastSha256}<br />
        Selection SHA-256: {result.selectionSha256}
        {result.regionalSharesSha256 && <><br />Regional shares SHA-256: {result.regionalSharesSha256}</>}
      </p>
    </div>}
  </details>;
}
