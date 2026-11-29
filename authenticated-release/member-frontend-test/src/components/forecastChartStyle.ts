// Display-only conventions shared by the current Overview and Sales Forecast.
// These settings do not transform observations or forecast quantities.
export const forecastChartStyle = {
  forecast: "var(--color-navy)",
  historical: "#71819c",
  dash: "5 4",
  weight: 2.5,
} as const;

const niceStep = (value: number) => {
  const power = 10 ** Math.floor(Math.log10(value));
  const fraction = value / power;
  return ([1, 2, 2.5, 5, 10].find((step) => step >= fraction) ?? 10) * power;
};

export function quantityAxis(values: unknown[], height: number) {
  const finite = values.filter(
    (value): value is number =>
      typeof value === "number" && Number.isFinite(value),
  );
  const minimum = finite.length ? Math.min(...finite) : 0;
  const maximum = finite.length ? Math.max(...finite) : 0;
  const intervals = Math.max(3, Math.min(9, Math.floor((height - 96) / 36)));
  // A line chart may use a cropped domain when zero would hide the variation.
  // Its rounded lower bound is also printed beside the legend.
  let lower =
    minimum > 0 && minimum > maximum * 0.25 ? minimum : Math.min(0, minimum);
  let upper = Math.max(0, maximum);
  if (lower === upper) {
    const padding = maximum === 0 ? 1 : Math.abs(maximum) * 0.1;
    lower = maximum === 0 ? 0 : minimum - padding;
    upper = maximum + padding;
  }
  let step = niceStep((upper - lower) / intervals);
  let first = Math.floor(lower / step),
    last = Math.ceil(upper / step);
  while (last - first > intervals) {
    step = niceStep(step * 1.01);
    first = Math.floor(lower / step);
    last = Math.ceil(upper / step);
  }
  const ticks = Array.from({ length: last - first + 1 }, (_, index) =>
    Number(((first + index) * step).toPrecision(14)),
  );
  return {
    // Guard against binary floating-point rounding at a domain endpoint.
    domain: [Math.min(ticks[0], minimum), Math.max(ticks.at(-1)!, maximum)] as [
      number,
      number,
    ],
    ticks,
    step,
    cropped: ticks[0] > 0,
  };
}

export function quantityTick(value: number, step: number) {
  const divisor = Math.abs(value) >= 1000 ? 1000 : 1;
  const scaledStep = step / divisor;
  let decimals = Math.max(0, -Math.floor(Math.log10(scaledStep)));
  if (!Number.isInteger(Number((scaledStep * 10 ** decimals).toPrecision(12))))
    decimals++;
  decimals = Math.min(20, decimals);
  const scaled = value / divisor;
  return (
    new Intl.NumberFormat("en-PH", {
      maximumFractionDigits: decimals,
      ...(scaled !== 0 && Math.abs(scaled) < 0.000001
        ? { notation: "scientific" as const, maximumSignificantDigits: 14 }
        : {}),
    }).format(scaled) + (divisor === 1000 ? "k" : "")
  );
}

export function exactQuantity(value: number) {
  return new Intl.NumberFormat("en-PH", {
    maximumSignificantDigits: 21,
    notation:
      value !== 0 && Math.abs(value) < 0.000001 ? "scientific" : "standard",
  }).format(value);
}
