export type CsvCell = string | number | boolean | null | undefined;

const csvCell = (value: CsvCell) => {
  let text = value == null ? "" : String(value);
  if (
    typeof value === "string" &&
    (/^[\t\r\n]/.test(value) || /^[=+@-]/.test(value.trimStart()))
  ) {
    text = "'" + text;
  }
  return `"${text.replace(/"/g, '""')}"`;
};

export function downloadCsv(
  filename: string,
  headers: string[],
  rows: CsvCell[][],
) {
  const content = [headers, ...rows]
    .map((row) => row.map(csvCell).join(","))
    .join("\r\n");
  const url = URL.createObjectURL(
    new Blob([`\uFEFF${content}\r\n`], {
      type: "text/csv;charset=utf-8",
    }),
  );
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function csvAvailability(status?: string) {
  if (status === "READY") return "Available";
  if (status === "PROVISIONAL") return "Provisional";
  return "Unavailable";
}
