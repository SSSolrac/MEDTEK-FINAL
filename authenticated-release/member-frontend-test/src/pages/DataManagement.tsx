import { DatasetInventory } from "../components/data-management/DatasetInventory";
import "../styles/data-management.css";
import { useEffect, useRef, useState } from "react";
import { Card, PageHeader } from "../components/ui";
import { whole, isAvailable } from "../utils/format";
import {
  artifactFiles,
  canRecalculate,
  localRecalculationAvailable,
  RecalculationError,
  recalculationService,
  salesDatasetIds,
  type ArtifactId,
  type RecalculationWorkspace,
  type SalesDatasetId,
  type UploadedSource,
} from "../services/recalculation";

const stages: Record<string, string> = {
  preparation: "Preparing sources",
  forecast: "Forecasting",
  simulation_inputs: "Preparing simulation inputs",
  simulation_validation: "Validating simulation inputs",
  simulation: "Simulating configurations",
};
const number = (value: unknown) =>
  isAvailable(value) ? whole(value) : "Not supplied";

export default function DataManagement() {
  const enabled = localRecalculationAvailable();
  const [workspace, setWorkspace] = useState<RecalculationWorkspace | null>(
    null,
  );
  const [dataset, setDataset] = useState<SalesDatasetId>("SALES_2025");
  const [file, setFile] = useState<File | null>(null);
  const [uploads, setUploads] = useState<UploadedSource[]>([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [creationUnknown, setCreationUnknown] = useState(false);
  const [runAttempted, setRunAttempted] = useState(false);
  const lock = useRef(false);
  const alive = useRef(true);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  async function perform(
    label: string,
    action: () => Promise<void>,
    mutation = false,
  ) {
    if (lock.current || !enabled) return;
    lock.current = true;
    setBusy(label);
    setError("");
    if (mutation) setNeedsRefresh(true);
    try {
      await action();
    } catch (cause) {
      if (alive.current) {
        if (label === "Refreshing status") setNeedsRefresh(true);
        setError(
          cause instanceof Error
            ? cause.message
            : "The request could not complete.",
        );
        if (
          label === "Creating workspace" &&
          cause instanceof RecalculationError &&
          cause.outcomeUnknown
        )
          setCreationUnknown(true);
      }
    } finally {
      lock.current = false;
      if (alive.current) setBusy("");
    }
  }
  function accept(result: RecalculationWorkspace) {
    if (alive.current) {
      setWorkspace(result);
      setNeedsRefresh(false);
    }
  }
  async function refresh() {
    if (!workspace) return;
    await perform("Refreshing status", async () =>
      accept(await recalculationService.status(workspace.run_token)),
    );
  }
  useEffect(() => {
    if (!enabled || busy || workspace?.status !== "RUNNING" || needsRefresh)
      return;
    const timer = window.setTimeout(() => {
      void refresh();
    }, 3000);
    return () => window.clearTimeout(timer);
  }, [enabled, busy, workspace, needsRefresh]);

  const frozen =
    runAttempted ||
    workspace?.status === "RUNNING" ||
    workspace?.status === "READY";
  const editable = enabled && !!workspace && !busy && !needsRefresh && !frozen;
  const artifacts =
    workspace?.status === "READY"
      ? (Object.keys(artifactFiles) as ArtifactId[]).filter((id) =>
          Object.hasOwn(workspace.simulation_artifacts ?? {}, id),
        )
      : [];

  return (
    <div className="data-management-page management-dashboard">
      <PageHeader eyebrow="" title="Data Management" />
      <p className="management-mode">
        {enabled ? "Local workspace tools available" : "View only"}
      </p>
      <DatasetInventory />
      {!enabled ? (
        <p className="management-scope-note">
          Workspace upload and processing tools are available only in local
          development.
        </p>
      ) : (
        <details className="card management-local-tools">
          <summary>Local workspace tools</summary>
          <p className="warning">
            <strong>Local development only.</strong> Backend authentication and
            workspace ownership are not enforced by these routes. This interface
            is not production-ready.
          </p>
          <p className="muted">
            Workspace outputs are separate from persisted DSS results. Nothing
            is automatically activated. Keep this page open; leaving it does not
            cancel server processing.
          </p>
          {busy && <p role="status">{busy}…</p>}
          {error && (
            <div className="warning" role="alert">
              {error}
            </div>
          )}
          {needsRefresh && workspace && (
            <p className="warning">
              Status must be refreshed before further source changes or
              processing.
            </p>
          )}
          {creationUnknown && (
            <p className="warning">
              Workspace creation is unconfirmed. Creation is disabled to avoid
              duplicate requests; check the local backend before starting a new
              session.
            </p>
          )}
          <Card
            className="management-step management-step-1"
            title="1. Create workspace"
            subtitle="Inherit existing prepared annual sales and references."
          >
            <button
              className="primary"
              disabled={
                !!busy ||
                creationUnknown ||
                (needsRefresh && !!workspace) ||
                workspace?.status === "RUNNING"
              }
              onClick={() =>
                void perform("Creating workspace", async () => {
                  const result = await recalculationService.create();
                  if (!alive.current) return;
                  accept(result);
                  setUploads([]);
                  setRunAttempted(false);
                  setFile(null);
                  if (input.current) input.current.value = "";
                })
              }
            >
              {workspace ? "Create new workspace" : "Create workspace"}
            </button>
          </Card>
          {workspace && (
            <>
              <Card
                className="management-step management-step-2"
                title="2. Upload sales dataset (optional)"
              >
                <p>
                  Prepared .xlsx sales workbooks, 2021–2025 only; maximum 100
                  MiB per file. Other annual sources are inherited.
                </p>
                <details>
                  <summary>Required workbook format</summary>
                  <p>
                    Use the existing model-ready sales schema, with invoice
                    dates and quantities, product and customer identifiers,
                    eligibility flags, location fields, category, and data
                    origin. Raw workbooks, CSV, later years, and reference
                    replacements are unsupported.
                  </p>
                </details>
                <p className="management-scope-note">
                  Uploading stages a prepared sales workbook. Validation and
                  recalculation require separate actions; existing forecasts and
                  saved simulations are not automatically refreshed or replaced.
                </p>
                <div className="data-management-fields">
                  <label>
                    Annual dataset
                    <select
                      value={dataset}
                      disabled={!editable}
                      onChange={(event) => {
                        setDataset(event.target.value as SalesDatasetId);
                        setFile(null);
                        if (input.current) input.current.value = "";
                      }}
                    >
                      {salesDatasetIds.map((id) => (
                        <option key={id}>{id}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Sales workbook
                    <input
                      ref={input}
                      type="file"
                      accept=".xlsx"
                      disabled={!editable}
                      onChange={(event) =>
                        setFile(event.target.files?.[0] ?? null)
                      }
                    />
                  </label>
                  <button
                    className="secondary"
                    disabled={!editable || !file}
                    onClick={() =>
                      void perform(
                        "Uploading source",
                        async () => {
                          const result = await recalculationService.upload(
                            workspace.run_token,
                            dataset,
                            file!,
                          );
                          if (!alive.current) return;
                          setUploads((previous) => [
                            ...previous.filter(
                              (item) => item.dataset_id !== result.dataset_id,
                            ),
                            result,
                          ]);
                          setFile(null);
                          if (input.current) input.current.value = "";
                          accept(
                            await recalculationService.status(
                              workspace.run_token,
                            ),
                          );
                        },
                        true,
                      )
                    }
                  >
                    Upload dataset
                  </button>
                  {file && (
                    <button
                      className="secondary"
                      disabled={!editable}
                      onClick={() => {
                        setFile(null);
                        if (input.current) input.current.value = "";
                      }}
                    >
                      Clear selection
                    </button>
                  )}
                </div>
                {uploads.length > 0 && (
                  <ul>
                    {uploads.map((item) => (
                      <li key={item.dataset_id}>
                        {item.dataset_id}: {item.original_filename} ·{" "}
                        {number(item.validation.rows)} rows ·{" "}
                        {number(item.validation.eligible_rows)} eligible rows
                      </li>
                    ))}
                  </ul>
                )}
                {frozen && (
                  <p className="muted">
                    Sources are locked after processing is requested. Create a
                    new workspace for a new calculation.
                  </p>
                )}
              </Card>
              <Card
                className="management-step management-step-3"
                title="3. Validate sources"
              >
                <p>
                  Validation:{" "}
                  <span className="evidence-status">
                    {workspace.validation_status ?? "Not supplied"}
                  </span>
                </p>
                <button
                  className="secondary"
                  disabled={!editable || !!file}
                  onClick={() =>
                    void perform(
                      "Validating sources",
                      async () =>
                        accept(
                          await recalculationService.validate(
                            workspace.run_token,
                          ),
                        ),
                      true,
                    )
                  }
                >
                  Validate sources
                </button>
                {canRecalculate(workspace) &&
                  !needsRefresh &&
                  !runAttempted && (
                    <p role="status">Backend validation permits processing.</p>
                  )}
                {!!workspace.source_validation?.length && (
                  <details>
                    <summary>Validation details</summary>
                    <div
                      className="table-scroll"
                      role="region"
                      aria-label="Source validation results"
                      tabIndex={0}
                    >
                      <table>
                        <thead>
                          <tr>
                            <th>Dataset</th>
                            <th>Rows</th>
                            <th>Eligible rows</th>
                            <th>Unmatched products</th>
                          </tr>
                        </thead>
                        <tbody>
                          {workspace.source_validation.map((item) => (
                            <tr key={item.dataset_id}>
                              <th>{item.dataset_id}</th>
                              <td>{number(item.rows)}</td>
                              <td>{number(item.eligible_rows)}</td>
                              <td>
                                {item.catalog_unmatched_products
                                  ? item.catalog_unmatched_products.join(
                                      ", ",
                                    ) || "None reported"
                                  : "Not supplied"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                )}
              </Card>
              <Card
                className="management-step management-step-4"
                title="4. Recalculate and monitor"
              >
                <div className="run-status">
                  <button
                    className="primary"
                    disabled={
                      !!busy ||
                      needsRefresh ||
                      runAttempted ||
                      !canRecalculate(workspace) ||
                      !!file
                    }
                    onClick={() => {
                      if (
                        lock.current ||
                        runAttempted ||
                        needsRefresh ||
                        !canRecalculate(workspace)
                      )
                        return;
                      setRunAttempted(true);
                      void perform(
                        "Starting recalculation",
                        async () =>
                          accept(
                            await recalculationService.run(workspace.run_token),
                          ),
                        true,
                      );
                    }}
                  >
                    Start recalculation
                  </button>
                  <button
                    className="secondary"
                    disabled={!!busy}
                    onClick={() => void refresh()}
                  >
                    Refresh status
                  </button>
                </div>
                <dl className="details" aria-live="polite">
                  <div>
                    <dt>Workflow status</dt>
                    <dd>{workspace.status}</dd>
                  </div>
                  <div>
                    <dt>Active stage</dt>
                    <dd>
                      {workspace.active_stage
                        ? (stages[workspace.active_stage] ??
                          workspace.active_stage)
                        : "Not supplied"}
                    </dd>
                  </div>
                  <div>
                    <dt>Forecast status</dt>
                    <dd>{workspace.forecast_status ?? "Not supplied"}</dd>
                  </div>
                  <div>
                    <dt>Simulation status</dt>
                    <dd>{workspace.simulation_status ?? "Not supplied"}</dd>
                  </div>
                  <div>
                    <dt>Recommendation status</dt>
                    <dd>{workspace.recommendation_status ?? "Not supplied"}</dd>
                  </div>
                  <div>
                    <dt>Weighted evaluation status</dt>
                    <dd>{workspace.evaluation_status ?? "Not supplied"}</dd>
                  </div>
                </dl>
                {!!workspace.blockers?.length && (
                  <div className="warning" role="alert">
                    <strong>Action required</strong>
                    <ul>
                      {workspace.blockers.map((message, index) => (
                        <li key={index}>{message}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {!!workspace.warnings?.length && (
                  <div className="warning">
                    <strong>Warnings</strong>
                    <ul>
                      {workspace.warnings.map((message, index) => (
                        <li key={index}>{message}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {workspace.status === "RUNNING" && (
                  <p className="muted">
                    Status refreshes automatically. The backend does not supply
                    progress percentages or completion estimates.
                  </p>
                )}
                {workspace.status === "FAILED" && runAttempted && (
                  <p>Create a new workspace to retry a failed calculation.</p>
                )}
              </Card>
              <Card
                className="management-step management-step-5"
                title="5. Download workspace results"
              >
                <p>
                  These files belong to this workspace. Existing dashboards
                  continue to show persisted runs.
                </p>
                {artifacts.length ? (
                  <ul className="workspace-artifacts">
                    {artifacts.map((id) => (
                      <li key={id}>
                        <span>{artifactFiles[id].label}</span>
                        <button
                          className="secondary"
                          disabled={!!busy || needsRefresh}
                          onClick={() =>
                            void perform("Downloading result", async () => {
                              const blob = await recalculationService.download(
                                workspace.run_token,
                                id,
                              );
                              if (!alive.current) return;
                              const url = URL.createObjectURL(blob);
                              const anchor = document.createElement("a");
                              anchor.href = url;
                              anchor.download = artifactFiles[id].filename;
                              document.body.appendChild(anchor);
                              anchor.click();
                              anchor.remove();
                              window.setTimeout(
                                () => URL.revokeObjectURL(url),
                                1000,
                              );
                            })
                          }
                        >
                          Download {artifactFiles[id].label}
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No completed results are available.</p>
                )}
              </Card>
            </>
          )}
        </details>
      )}
    </div>
  );
}
