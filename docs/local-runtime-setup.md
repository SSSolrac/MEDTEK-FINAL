# Local runtime setup

Use the combined checkout, an installed backend Python environment, and `npm ci`. Never point development initialization or migrations at the original database. This guide does not run forecasting or simulation.

## Private development database

Obtain the authorized SQLite database and the five validated `Sales_MODEL_READY_2021.xlsx` through `Sales_MODEL_READY_2025.xlsx` workbooks separately. These are not Git assets. Set `MEDTEK_SOURCE_DB` and `MEDTEK_PRIVATE_SALES_DIR` in your local shell to their locations; do not put those paths in committed files.

From the repository root, create a new database using SQLite's backup API:

```sh
python - <<'PY'
import os, sqlite3
from pathlib import Path
source = Path(os.environ['MEDTEK_SOURCE_DB']).expanduser().resolve()
target = Path('backend/data/medtek_final_dev.db').resolve()
assert source != target and source.is_file()
if target.exists():
    raise SystemExit('Preserve the existing development database; choose another destination.')
target.parent.mkdir(parents=True, exist_ok=True)
with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as original:
    with sqlite3.connect(target) as development:
        original.backup(development)
        assert development.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
print(target)
PY
```

Copy `backend/.env.example` to `backend/.env` only if no local configuration exists. Set `MEDTEK_DATABASE_PATH` to the printed **development** path. The API and monthly ingestion share this setting. It takes precedence over `DATABASE_URL`; if both are blank the default is `backend/data/medtek_dss.db`. A relative path is resolved against the process working directory, so use an absolute path in the ignored local environment file. Do not commit that file. Do not migrate the source database.

Initialize with the existing supported workflow:

```sh
python backend/automation/initialize_sales_datamart.py \
  --sales-directory "$MEDTEK_PRIVATE_SALES_DIR"
```

Initialization validates all five workbooks, reconciles historical source keys, and rebuilds curated marts only when needed. Repeating it with unchanged workbooks preserves facts without duplicating them. Existing forecast, simulation, and original sales tables remain intact. Monthly ingestion additionally expects the authorized workbook directory at `backend/data/model_ready/sales` and CSV drops at `backend/data/monthly_sales_incoming`; see `backend/automation/README.md`. No new monthly CSV is required for historical runtime verification.

## Private exploratory inputs

Obtain the authorized proposed-TLC archive, the validated frozen pair directory containing `paired_summary.json` and `paired_result.json`, and the reconciled `valuation_exposure_readiness.csv`. Set the local shell variables `MEDTEK_PROPOSAL_ARCHIVE`, `MEDTEK_FROZEN_CACHE`, and `MEDTEK_EXPOSURE_CSV` to these private locations. For sensitivity verification, also set `MEDTEK_DELIVERY_EVIDENCE` to the external directory containing `CENTRALIZED_event_reconciliation.json` and `PROPOSED_DECENTRALIZED_SUPPLIER_DIRECT_TO_HUB_event_reconciliation.json` from the reconciled customer-delivery review.

```sh
python backend/tools/install_exploratory_proposal.py \
  --archive "$MEDTEK_PROPOSAL_ARCHIVE" \
  --cache "$MEDTEK_FROZEN_CACHE" \
  --exposure "$MEDTEK_EXPOSURE_CSV" \
  --sensitivity-evidence "$MEDTEK_DELIVERY_EVIDENCE" \
  --destination backend/data/exploratory_decision/versions/runtime-v1 \
  --version runtime-v1
```

The installer refuses an existing destination, copies only selected inert inputs, pins frozen file hashes, and validates the calculation. It never executes archive code or reruns simulation. Installation was verified on the final checkout and reproduces the regression baseline. The runtime calculation files are self-contained. Sensitivity metadata references the original authorized archive and external delivery evidence, records their hashes, and does not copy those exports. Keep them available or explicitly override their locations when moving computers. Set `MEDTEK_EXPLORATORY_INPUT_DIR` in `backend/.env` to its absolute local path. If you already have reviewed edits, preserve that revision; do not overwrite it with the archive.

Editable files in `proposed_inputs/` are `component_costs.csv`, `holding_assumption.json`, `missing_valuation_overrides.csv`, `resource_assumptions.csv`, and `normalization_proposal.json`. The source valuation register is private financial evidence. Preserve frozen quantity-days, base UOMs, and manifest fingerprints. Keep every revision proposed/unapproved; changing a value does not constitute approval. The API reloads these files on every request. See `exploratory-decision-integration.md` for schemas and boundary rules. Real cost values and frozen datasets deliberately have no public sample substitute.

## Start the backend and frontend

From `backend/`:

```sh
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

From the repository root, configure the ignored `.env.local` using these non-sensitive settings, then run `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort`:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000/api
VITE_SIMULATION_API_URL=http://127.0.0.1:8000/api
VITE_AUTH_MODE=preview
```

Use `http://127.0.0.1:5173`. Both API bases must identify the same combined backend. The backend already allows this frontend origin. Port changes require matching local API settings and an allowed frontend origin. Restart the backend after changing its environment configuration.

Preview login is the existing local access mode, not production authentication. The combined FastAPI application does not implement `/api/auth/*`; enabling API authentication requires the separate authentication service. Do not claim preview mode provides production access control.

## Runtime checks and interpretation

Check HTTP 200 for `/api/health`, `/api/analytics`, `/api/forecast-options`, and `/api/simulation/exploratory-decision`. Visit Historical Analytics, Sales Forecast, Simulation, Scenario Comparison, and Decision Support. Load stored results only; do not trigger new forecasting or simulation.

The verified historical mart has 60 covered months, 148,065 source records and 137,089 eligible records. The copied database supplies one forecast year, 737 product options and nine region options (including aggregate options). Decision Support calculates Centralized TLC PHP 111,225,796.67 / score 75.6910 and Decentralized TLC PHP 175,078,562.66 / score 75.2989, provisionally preferring Centralized. These are verification targets, never values to inject into application responses.

Stored Simulation and Scenario Comparison retain the copied legacy run, including its incomplete cost/resource evidence. Their NOT_READY labels are expected; they are not the accepted form of the independent frozen exploratory experiment. The exploratory pair retains 71,326 demand rows, 316,239.8449677472 units and 34 comparison checks. Strict operational TLC, accepted conditional TLC and accepted recommendation remain NOT_READY.

Before sharing code, run `git diff --check`, inspect `git status --short --untracked-files=all`, and verify local database, `.env` files, private proposal directories and runtime reports are ignored. Never force-add them. Runtime responses, screenshots, fingerprints and logs belong under ignored `backend/audit_evidence/runtime_verification/`.

## Reproduce sensitivity and revision-aware regression tests

The private manifest records `sensitivity_inputs.archive`, `delivery_evidence_dir`, and delivery file fingerprints. The verifier uses temporary symlinks to immutable evidence and copies only editable assumptions into its scratch calculation directory; OS symlink support is required. The verifier reads proposed shipment units/rates and the original comparison grid directly from inert members in the referenced ZIP, never executes archive code, and recalculates scores through the existing calculator. It does not require a sibling checkout or a Downloads folder.

```sh
python backend/tools/verify_exploratory_sensitivity.py \
  --source "$MEDTEK_EXPLORATORY_INPUT_DIR" \
  --output backend/audit_evidence/local_sensitivity
```

If `MEDTEK_EXPLORATORY_INPUT_DIR` is set in `backend/.env` rather than exported by the shell, omit `--source`; the verifier loads the same configuration. To relocate external evidence, pass `--archive "$MEDTEK_PROPOSAL_ARCHIVE" --delivery-evidence "$MEDTEK_DELIVERY_EVIDENCE"`. The archive fingerprint must still match the installed revision, and pinned delivery evidence must remain unchanged. Missing inputs identify the path/option to supply. No financial value is invented or approved.

When local policy prohibits copying private inputs into a checkout, install to a private external directory and configure its path. To create a new local manifest referencing an already provisioned private installation without copying its data, add `--reference-inputs "$MEDTEK_EXISTING_PRIVATE_INPUTS"` to the installer command. This option requires OS symlink support. Only the new manifest is a regular file; the private inputs and frozen evidence remain referenced at their existing locations. Never commit the manifest's local paths or the links. On systems without symlink support, use a private external installation directory instead.

From `backend/`, run:

```sh
python -m pytest tests/test_exploratory_decision.py tests/test_exploratory_sensitivity.py \
  tests/test_exploratory_portability.py tests/test_monthly_ingestion_datamart.py -q
```

These tests select the actual configured revision, regardless of its folder/version name. An explicitly configured missing or malformed revision fails; only an unconfigured checkout without private inputs can skip installation-dependent tests. Installer tests use the archive reference in the manifest or the optional `MEDTEK_PROPOSAL_ARCHIVE` environment variable. Sensitivity evidence is also required by its tests. The published numerical baseline remains a regression target for the supplied baseline proposal; legitimate edited revisions are selected correctly but may intentionally differ from those baseline targets.
