import { amount } from "./api";
export function Table({
  rows,
  columns,
}: {
  rows: Record<string, unknown>[];
  columns: string[];
}) {
  return (
    <div
      className="integration-table"
      role="region"
      aria-label="Scrollable data table"
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th
                key={c}
                scope="col"
                className={
                  rows.some((r) => typeof r[c] === "number")
                    ? "numeric"
                    : undefined
                }
              >
                {c.replaceAll("_", " ")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {columns.map((c) => (
                <td
                  key={c}
                  className={typeof r[c] === "number" ? "numeric" : undefined}
                >
                  {r[c] == null
                    ? "Unavailable"
                    : typeof r[c] === "number"
                      ? amount(r[c] as number)
                      : String(r[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No records available.</p>}
    </div>
  );
}
