// Prepared-source workflow only. This service deliberately has no activation operation.
const env = (
  import.meta as ImportMeta & { env: Record<string, string | boolean> }
).env;
const baseUrl = String(
  env.VITE_SIMULATION_API_URL || "http://127.0.0.1:8000/api",
).replace(/\/$/, "");
export const salesDatasetIds = [
  "SALES_2021",
  "SALES_2022",
  "SALES_2023",
  "SALES_2024",
  "SALES_2025",
] as const;
export type SalesDatasetId = (typeof salesDatasetIds)[number];
export const artifactFiles = {
  forecast_selection: {
    label: "Forecast model selection",
    filename: "FORECAST_MODEL_SELECTION_RESULTS.csv",
  },
  forecast: { label: "Sales forecast", filename: "SALES_FORECAST_OUTPUT.csv" },
  demand: { label: "Fulfillment workload", filename: "SIM_DEMAND_INPUT.csv" },
  assumptions: {
    label: "Assumptions register",
    filename: "SIM_ASSUMPTION_REGISTER.csv",
  },
  preflight: {
    label: "Simulation validation",
    filename: "WORKFLOW_PREFLIGHT.csv",
  },
  run_summary: { label: "Simulation summary", filename: "SIM_RUN_SUMMARY.csv" },
  kpis: { label: "KPI comparison", filename: "SIM_KPI_COMPARISON.csv" },
  costs: { label: "Cost comparison", filename: "SIM_COST_COMPARISON.csv" },
  recommendation: {
    label: "Recommendation",
    filename: "SIM_RECOMMENDATION.json",
  },
  evaluation: {
    label: "Weighted evaluation",
    filename: "SIM_WEIGHTED_EVALUATION.json",
  },
} as const;
export type ArtifactId = keyof typeof artifactFiles;
export interface SourceValidation {
  dataset_id: string;
  rows?: number | null;
  eligible_rows?: number | null;
  catalog_unmatched_products?: string[];
}
export interface RecalculationWorkspace {
  run_token: string;
  status: string;
  validation_status?: string;
  forecast_status?: string;
  simulation_status?: string;
  recommendation_status?: string;
  evaluation_status?: string;
  active_stage?: string | null;
  warnings?: string[];
  blockers?: string[];
  source_validation?: SourceValidation[];
  simulation_artifacts?: Record<string, unknown>;
}
export interface UploadedSource {
  dataset_id: SalesDatasetId;
  original_filename: string;
  validation: SourceValidation;
}

const loopback = (host: string) =>
  ["localhost", "127.0.0.1", "[::1]"].includes(host);
export function localRecalculationAvailable(): boolean {
  try {
    const backend = new URL(baseUrl, window.location.href);
    return (
      env.DEV === true &&
      loopback(window.location.hostname) &&
      loopback(backend.hostname) &&
      ["http:", "https:"].includes(backend.protocol) &&
      !backend.username &&
      !backend.password
    );
  } catch {
    return false;
  }
}
export class RecalculationError extends Error {
  constructor(
    message: string,
    public outcomeUnknown = false,
  ) {
    super(message);
  }
}
function workspacePath(token: string) {
  if (!/^[a-f0-9]{32}$/.test(token))
    throw new RecalculationError("Workspace identifier is invalid.");
  return `/recalculations/${token}`;
}
async function send(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  if (!localRecalculationAvailable())
    throw new RecalculationError(
      "Data Management is available only in local development with a loopback backend.",
    );
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      credentials: "include",
      redirect: "error",
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new RecalculationError(
      "The backend response could not be confirmed. Refresh status before continuing; the request may have reached the server.",
      options.method === "POST",
    );
  }
  if (!response.ok) {
    let message = "Data Management request failed.";
    try {
      const data = await response.json();
      if (typeof data.detail === "string") message = data.detail;
      else if (typeof data.message === "string") message = data.message;
      else if (Array.isArray(data.detail))
        message = data.detail
          .map((item: { msg?: string }) => item.msg || "Invalid request")
          .join("; ");
    } catch {
      /* Preserve a clear error for non-JSON failures. */
    }
    throw new RecalculationError(
      message,
      options.method === "POST" && response.status >= 500,
    );
  }
  return response;
}
async function json<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await send(path, options);
  try {
    if (!response.headers.get("content-type")?.includes("application/json"))
      throw new Error();
    return (await response.json()) as T;
  } catch {
    throw new RecalculationError(
      "Unable to read the backend response. Refresh status before continuing.",
      options?.method === "POST",
    );
  }
}
function readWorkspace(
  data: RecalculationWorkspace,
  token?: string,
): RecalculationWorkspace {
  if (
    !data ||
    !/^[a-f0-9]{32}$/.test(data.run_token) ||
    typeof data.status !== "string" ||
    (token && data.run_token !== token)
  ) {
    throw new RecalculationError(
      "The backend did not supply a matching workspace status.",
      true,
    );
  }
  return data;
}
export function canRecalculate(
  workspace: RecalculationWorkspace | null,
): boolean {
  return (
    workspace?.status === "VALIDATED" &&
    workspace.validation_status === "READY" &&
    Array.isArray(workspace.blockers) &&
    workspace.blockers.length === 0
  );
}
export const recalculationService = {
  create: async () =>
    readWorkspace(
      await json<RecalculationWorkspace>("/recalculations/workspaces", {
        method: "POST",
      }),
    ),
  status: async (token: string) =>
    readWorkspace(
      await json<RecalculationWorkspace>(workspacePath(token)),
      token,
    ),
  validate: async (token: string) =>
    readWorkspace(
      await json<RecalculationWorkspace>(`${workspacePath(token)}/validate`, {
        method: "POST",
      }),
      token,
    ),
  run: async (token: string) =>
    readWorkspace(
      await json<RecalculationWorkspace>(`${workspacePath(token)}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      }),
      token,
    ),
  upload: async (token: string, dataset: SalesDatasetId, file: File) => {
    if (!salesDatasetIds.includes(dataset))
      throw new RecalculationError("Unsupported annual dataset.");
    if (
      !/\.xlsx$/i.test(file.name) ||
      file.size === 0 ||
      file.size > 100 * 1024 * 1024
    )
      throw new RecalculationError(
        "Choose a nonempty .xlsx workbook no larger than 100 MiB.",
      );
    const body = new FormData();
    body.append("file", file);
    const result = await json<UploadedSource>(
      `${workspacePath(token)}/sources/${dataset}`,
      { method: "POST", body },
    );
    if (
      !result ||
      result.dataset_id !== dataset ||
      !result.validation ||
      typeof result.original_filename !== "string"
    )
      throw new RecalculationError(
        "The backend did not confirm the uploaded source.",
        true,
      );
    return result;
  },
  download: async (token: string, artifact: ArtifactId) => {
    if (!Object.hasOwn(artifactFiles, artifact))
      throw new RecalculationError("Unsupported result file.");
    const response = await send(
      `${workspacePath(token)}/artifacts/${artifact}`,
    );
    if (response.headers.get("content-type")?.includes("text/html"))
      throw new RecalculationError("The backend did not return a result file.");
    const blob = await response.blob();
    if (!blob.size)
      throw new RecalculationError(
        "The backend returned an empty result file.",
      );
    return blob;
  },
};
