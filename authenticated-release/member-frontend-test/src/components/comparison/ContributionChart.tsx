import { useState, useEffect, useRef } from "react";
import type { ComparisonCriterion } from "./evaluationPresentation";
import { scoreNumber } from "./evaluationPresentation";
import { Card } from "../ui";

export function ContributionChart({
  rows,
  caption,
}: {
  rows: ComparisonCriterion[];
  caption?: string | null;
}) {
  const [tooltip, setTooltip] = useState<string | null>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const [frameSize, setFrameSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const frame = frameRef.current;
    if (!frame) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setFrameSize((previous) =>
        previous.width === width && previous.height === height
          ? previous
          : { width, height },
      );
    });
    observer.observe(frame);
    return () => observer.disconnect();
  }, []);
  const chartHeight =
    frameSize.width > 0
      ? (frameSize.height * 450) / frameSize.width
      : rows.length * 48 + 70;
  const plotBottom = chartHeight - 60;
  const rowSpacing = (plotBottom - 12) / rows.length;
  const differences = rows.map((row) => ({
    ...row,
    delta: row.values[1].contribution! - row.values[0].contribution!,
  }));
  const maximum = Math.max(0, ...differences.map((row) => Math.abs(row.delta)));
  const target = maximum ? maximum / 4 : 1;
  const power = 10 ** Math.floor(Math.log10(target));
  const step = [1, 2, 2.5, 5, 10]
    .map((n) => n * power)
    .find((n) => n >= target)!;
  const bound = Math.max(step, Math.ceil(maximum / step) * step);
  const count = Math.round(bound / step);
  const x = (n: number) => 258 + (n / bound) * 116;
  const short: Record<string, string> = {
    TOTAL_LOGISTICS_COST: "Logistics cost",
    DELIVERY_SERVICE_LEVEL_OTIF: "OTIF",
    LEAD_TIME: "Lead time",
    ORDER_FULFILLMENT_RATE: "Fulfillment",
    PRODUCT_AVAILABILITY: "Availability",
    STOCKOUT_EVENT_RATE: "Stockout rate",
    RESOURCE_UTILIZATION: "Utilization",
  };
  return (
    <Card
      title="Score Gap by Criterion"
      className="comparison-contribution-panel"
    >
      <p className="comparison-note">Decentralized − Centralized</p>
      <div className="comparison-chart-directions">
        <span>Favors Centralized</span>
        <span>Favors Decentralized</span>
      </div>
      <div className="comparison-chart-frame" ref={frameRef}>
        <svg
          viewBox={`0 0 450 ${chartHeight}`}
          role="group"
          aria-label="Weighted contribution differences"
        >
          {Array.from(
            { length: count * 2 + 1 },
            (_, i) => (i - count) * step,
          ).map((t) => (
            <g key={t}>
              <line
                x1={x(t)}
                x2={x(t)}
                y1={12}
                y2={plotBottom}
                stroke={t === 0 ? "#8190a3" : "#e4e8ee"}
                strokeDasharray={t === 0 ? undefined : "3 4"}
              />
              <text
                x={x(t)}
                y={plotBottom + 22}
                textAnchor="middle"
                className={`comparison-axis${Math.abs(t) < bound && Math.round(t / step) % 2 !== 0 ? " comparison-minor-tick" : ""}`}
              >
                {t > 0 ? "+" : ""}
                {Number(t.toPrecision(5))}
              </text>
            </g>
          ))}
          {differences.map((row, i) => {
            const cy = 12 + (i + 0.5) * rowSpacing;
            const label =
              row.delta === 0
                ? "Tie"
                : `${row.delta > 0 ? "+" : "−"}${Math.abs(row.delta) < 0.0005 ? "<0.001" : scoreNumber(Math.abs(row.delta))}`;
            const exact = `${row.label}: Centralized ${row.values[0].contribution}, Decentralized ${row.values[1].contribution}; difference ${row.delta} weighted score points.`;
            return (
              <g
                key={row.code}
                tabIndex={0}
                role="img"
                aria-label={exact}
                onFocus={() => setTooltip(exact)}
                onBlur={() => setTooltip(null)}
                onMouseEnter={() => setTooltip(exact)}
                onMouseLeave={() => setTooltip(null)}
              >
                <rect
                  x={0}
                  y={cy - 20}
                  width={400}
                  height={40}
                  fill="transparent"
                />
                <text x={0} y={cy + 4} className="comparison-chart-label">
                  {short[row.code] ?? row.label}
                </text>
                {row.delta === 0 ? (
                  <circle cx={x(0)} cy={cy} r={4} fill="#7c8796" />
                ) : (
                  <rect
                    x={Math.min(x(0), x(row.delta))}
                    y={cy - 5}
                    width={Math.abs(x(row.delta) - x(0))}
                    height={10}
                    rx={2}
                    fill={
                      row.delta > 0
                        ? "var(--scenario-decentralized)"
                        : "var(--scenario-centralized)"
                    }
                  />
                )}
                <text
                  x={
                    row.delta === 0
                      ? x(0) + 10
                      : row.delta > 0
                        ? Math.max(x(row.delta) + 6, x(0) + 10)
                        : Math.min(x(row.delta) - 6, x(0) - 10)
                  }
                  y={cy - 10}
                  textAnchor={row.delta < 0 ? "end" : "start"}
                  className="comparison-chart-value"
                >
                  {label}
                </text>
              </g>
            );
          })}
          <text
            x={258}
            y={plotBottom + 48}
            textAnchor="middle"
            className="comparison-axis"
          >
            Score points
          </text>
        </svg>
        {tooltip && (
          <div className="comparison-chart-tooltip" role="tooltip">
            {tooltip}
          </div>
        )}
      </div>
      {caption && (
        <p className="comparison-driver comparison-chart-caption">{caption}</p>
      )}
    </Card>
  );
}
