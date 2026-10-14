"""Workspace-backed recalculation; never writes global analytical outputs or DB.

Analytics modules own formulas and fixed __file__ paths, CLI argv and import-time
loggers. They run through direct entry functions in a copied package in a child
interpreter, avoiding process-wide monkeypatching of path globals in the API.
"""
from contextlib import contextmanager, closing
import errno
try:
    import fcntl
except ImportError:  # Windows
    import msvcrt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import uuid

import pandas as pd

from services.governed_assumptions import read_existing_register
from services.source_validation import DATASETS, MAX_UPLOAD_BYTES, SourceValidationError, validate_sales_file

BACKEND = Path(__file__).resolve().parents[1]
REFERENCE_FOLDERS = ('product', 'stock_transfer', '3pl', 'forwarder_brokerage', '2go', 'simulation_inputs')
STAGES = ('preparation', 'forecast', 'simulation_inputs', 'simulation_validation', 'simulation')
ARTIFACTS = {
    'forecast_selection': 'data/outputs/forecasting/FORECAST_MODEL_SELECTION_RESULTS.csv',
    'forecast': 'data/outputs/forecasting/SALES_FORECAST_OUTPUT.csv',
    'demand': 'data/outputs/simulation_inputs/SIM_DEMAND_INPUT.csv',
    'assumptions': 'data/outputs/simulation_inputs/SIM_ASSUMPTION_REGISTER.csv',
    'preflight': 'data/outputs/simulation_inputs/WORKFLOW_PREFLIGHT.csv',
    'run_summary': 'data/outputs/simulation_runs/SIM_RUN_SUMMARY.csv',
    'kpis': 'data/outputs/simulation_runs/SIM_KPI_COMPARISON.csv',
    'costs': 'data/outputs/simulation_runs/SIM_COST_COMPARISON.csv',
    'recommendation': 'data/outputs/simulation_runs/SIM_RECOMMENDATION.json',
    'evaluation': 'data/outputs/simulation_runs/SIM_WEIGHTED_EVALUATION.json',
}


class WorkspaceNotFound(ValueError):
    pass


class WorkspaceBusy(ValueError):
    pass


def _lock_file(stream, *, blocking):
    if 'fcntl' in globals():
        flags = fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB)
        fcntl.flock(stream, flags)
        return
    stream.seek(0)
    if stream.seek(0, os.SEEK_END) == 0:
        stream.write(' ')
        stream.flush()
    stream.seek(0)
    mode = msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK
    try:
        msvcrt.locking(stream.fileno(), mode, 1)
    except PermissionError as exc:
        if blocking:
            raise
        raise BlockingIOError(errno.EAGAIN, 'Workspace lock is already held.') from exc


def _unlock_file(stream):
    if 'fcntl' in globals():
        fcntl.flock(stream, fcntl.LOCK_UN)
    else:
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path, value):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    os.replace(temporary, path)


class RecalculationService:
    def __init__(self, *, backend=BACKEND, workspace_root=None, data_root=None, stage_executor=None):
        self.backend = Path(backend).resolve()
        self.data_root = Path(data_root or self.backend / 'data').resolve()
        self.workspace_root = Path(workspace_root or self.backend / 'data/workspaces').resolve()
        self.stage_executor = stage_executor  # Test injection; never client-controlled.

    def _workspace(self, token):
        if not re.fullmatch(r'[a-f0-9]{32}', token):
            raise WorkspaceNotFound('Invalid workspace identifier.')
        path = self.workspace_root / token
        if path.is_symlink() or not path.is_dir():
            raise WorkspaceNotFound('Workspace not found.')
        return path

    @contextmanager
    def _lock(self, workspace):
        with (workspace / '.lock').open('a') as stream:
            try:
                _lock_file(stream, blocking=False)
            except BlockingIOError:
                raise WorkspaceBusy('A workspace operation is already running.') from None
            try:
                yield
            finally:
                _unlock_file(stream)

    def create(self):
        token = uuid.uuid4().hex
        workspace = self.workspace_root / token
        inputs = workspace / 'inputs/data'
        inputs.mkdir(parents=True)
        try:
            # Snapshot supported prepared sources/references, never production DB.
            shutil.copytree(self.data_root / 'model_ready', inputs / 'model_ready')
            for folder in REFERENCE_FOLDERS:
                source = self.data_root / 'outputs' / folder
                if source.exists():
                    shutil.copytree(source, inputs / 'outputs' / folder)
            manifest = {
                'run_token': token, 'source_contract': 'MODEL_READY_ANNUAL_SALES_2021_2025_V1',
                'baseline_inputs': {str(p.relative_to(workspace)): sha256(p) for p in inputs.rglob('*') if p.is_file()},
                'uploads': [], 'selected_uploads': {},
            }
            atomic_json(workspace / 'manifest.json', manifest)
            result = {'run_token': token, 'status': 'STAGED', 'validation_status': 'NOT_READY',
                      'forecast_status': 'NOT_READY', 'simulation_status': 'NOT_READY',
                      'recommendation_status': 'NOT_READY', 'forecast_output_id': None,
                      'simulation_artifacts': {}, 'workload_hash': None,
                      'warnings': ['Prepared product, route, mapping and cost references are inherited snapshots; only explicitly identified sales datasets may be replaced.'],
                      'blockers': [], 'persistence_occurred': False, 'accepted_dataset_ids': list(DATASETS)}
            atomic_json(workspace / 'result.json', result)
            return result
        except Exception:
            # Keep failed snapshot evidence; do not advertise a usable workspace.
            atomic_json(workspace / 'result.json', {'run_token': token, 'status': 'FAILED',
                        'blockers': ['Required prepared source snapshots could not be created.'], 'persistence_occurred': False})
            raise SourceValidationError('Required prepared source snapshots could not be created.') from None

    def result(self, token):
        return json.loads((self._workspace(token) / 'result.json').read_text())

    def stage(self, token, dataset_id, filename, stream):
        workspace = self._workspace(token)
        if dataset_id not in DATASETS:
            raise SourceValidationError('Unsupported dataset identifier.')
        if not filename or '/' in filename or '\\' in filename or len(filename) > 150 or Path(filename).suffix.lower() != '.xlsx':
            raise SourceValidationError('Use a plain .xlsx filename, without a filesystem path.')
        with self._lock(workspace):
            result = self.result(token)
            if result['status'] in {'RUNNING', 'READY'}:
                raise WorkspaceBusy('Sources are frozen for a running/completed calculation; create a new workspace.')
            version = uuid.uuid4().hex
            target = workspace / 'uploads' / dataset_id / (version + '.xlsx')
            target.parent.mkdir(parents=True, exist_ok=True)
            count = 0
            with target.open('xb') as output:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    count += len(chunk)
                    if count > MAX_UPLOAD_BYTES:
                        target.unlink(missing_ok=True)
                        raise SourceValidationError('Upload exceeds 100 MiB.')
                    output.write(chunk)
            try:
                evidence = validate_sales_file(target, dataset_id)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            manifest = json.loads((workspace / 'manifest.json').read_text())
            item = {'dataset_id': dataset_id, 'version': version, 'original_filename': filename,
                    'path': str(target.relative_to(workspace)), 'sha256': sha256(target), 'bytes': count}
            manifest['uploads'].append(item)
            manifest['selected_uploads'][dataset_id] = item
            atomic_json(workspace / 'manifest.json', manifest)
            result.update(status='STAGED', validation_status='NOT_READY', blockers=[])
            atomic_json(workspace / 'result.json', result)
            return {**item, 'validation': evidence}

    def _sources(self, workspace):
        manifest = json.loads((workspace / 'manifest.json').read_text())
        for dataset, filename in DATASETS.items():
            selected = manifest['selected_uploads'].get(dataset)
            path = workspace / selected['path'] if selected else workspace / 'inputs/data/model_ready/sales' / filename
            expected = selected['sha256'] if selected else manifest['baseline_inputs'].get(str(path.relative_to(workspace)))
            if not path.is_file() or path.is_symlink() or expected != sha256(path):
                raise SourceValidationError(f'{dataset} snapshot is missing or its checksum changed.')
            yield dataset, path

    def _validate(self, workspace):
        manifest = json.loads((workspace / 'manifest.json').read_text())
        for relative, expected in manifest['baseline_inputs'].items():
            path = workspace / relative
            if path.is_symlink() or not path.is_file() or sha256(path) != expected:
                raise SourceValidationError('A prepared source/reference snapshot checksum changed.')
        required_references = {
            'outputs/product/PRODUCT_SIMULATION_MASTER.csv': {'Product_ID', 'Simulation_Use'},
            'outputs/stock_transfer/ROUTE_PARAMETER_MASTER.csv': {'Origin_Hub', 'Destination_Hub', 'Transport_Mode'},
            'outputs/3pl/3PL_ROUTE_COST_REFERENCE.csv': {'Origin_Normalized', 'Transport_Mode_Normalized'},
            'outputs/2go/2GO_RATE_REFERENCE.csv': {'Rate_Card', 'Rate_Group'},
            'outputs/2go/2GO_PORT_CLUSTER_MAP.csv': {'Port_Code', 'Service_Cluster'},
            'model_ready/simulation/SIM_SHIPPING_WEIGHT_NORMALIZATION_FINAL.csv': {'Product_ID', 'Shipping_Weight_KG'},
            'model_ready/simulation/SIM_OPERATING_COST_INPUT.csv': {'Hub_ID'},
            'model_ready/simulation/SIM_HUB_REGION_MAP_APPROVED.csv': {'Region', 'Primary_Hub', 'Allocation_Share'},
        }
        for relative, required in required_references.items():
            path = workspace / 'inputs/data' / relative
            if not path.is_file():
                raise SourceValidationError('Required prepared reference is missing: ' + relative)
            try:
                columns = set(pd.read_csv(path, nrows=0).columns)
            except (ValueError, OSError):
                raise SourceValidationError('Required prepared reference is unreadable: ' + relative) from None
            if not required.issubset(columns):
                raise SourceValidationError('Required prepared reference schema is invalid: ' + relative)
        master = workspace / 'inputs/data/outputs/product/PRODUCT_SIMULATION_MASTER.csv'
        if not master.is_file():
            raise SourceValidationError('Prepared product master snapshot is required.')
        products = set(pd.read_csv(master, usecols=['Product_ID']).Product_ID.dropna().astype(str).str.strip())
        actual = {p.name for p in (workspace / 'inputs/data/model_ready/sales').glob('Sales_MODEL_READY_*.xlsx')}
        if actual != set(DATASETS.values()):
            raise SourceValidationError('The annual sales bundle must contain exactly the supported 2021–2025 workbook filenames.')
        evidence = [validate_sales_file(path, dataset, products) for dataset, path in self._sources(workspace)]
        if not any(item['eligible_rows'] for item in evidence):
            raise SourceValidationError('No eligible sales evidence is available.')
        read_existing_register(workspace / 'inputs/data/outputs/simulation_inputs/SIM_ASSUMPTION_REGISTER.csv')
        return evidence

    def validate(self, token):
        workspace = self._workspace(token)
        with self._lock(workspace):
            result = self.result(token)
            if result['status'] in {'RUNNING', 'READY'}:
                raise WorkspaceBusy('Calculation sources are already frozen.')
            try:
                result['source_validation'] = self._validate(workspace)
                unmatched = set().union(*(set(item['catalog_unmatched_products']) for item in result['source_validation']))
                if unmatched:
                    warning = f'{len(unmatched)} historical product identifiers lack a current catalog match; existing preparation retains their reconciliation/exclusion evidence. No physical eligibility is invented.'
                    if warning not in result['warnings']:
                        result['warnings'].append(warning)
                result.update(status='VALIDATED', validation_status='READY', blockers=[])
            except (ValueError, OSError, KeyError) as exc:
                result.update(status='FAILED', validation_status='NOT_READY', blockers=[str(exc).splitlines()[0][:500]])
            atomic_json(workspace / 'result.json', result)
            return result

    def reserve(self, token, seed=42):
        if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
            raise SourceValidationError('Seed must be an integer between 0 and 4294967295.')
        workspace = self._workspace(token)
        with self._lock(workspace):
            result = self.result(token)
            if result['status'] != 'VALIDATED':
                raise WorkspaceBusy('Validate the workspace successfully before recalculation; completed workspaces are immutable.')
            result.update(status='RUNNING', seed=seed)
            atomic_json(workspace / 'result.json', result)
        return result

    def _runtime(self, workspace):
        runtime = workspace / 'runtime'
        runtime.mkdir(exist_ok=False)
        for package in ('analytics', 'app', 'services'):
            shutil.copytree(self.backend / package, runtime / package,
                            ignore=shutil.ignore_patterns('__pycache__', '*backup*', '*.before*', 'tests', '_misplaced_simulation_backup'))
        shutil.copytree(workspace / 'inputs/data', runtime / 'data')
        for dataset, source in self._sources(workspace):
            shutil.copy2(source, runtime / 'data/model_ready/sales' / DATASETS[dataset])
        # Stale forecasts/checkpoints must never be resumed for a new source bundle.
        (runtime / 'data/outputs/forecasting').mkdir(parents=True, exist_ok=True)
        manifest = json.loads((workspace / 'manifest.json').read_text())
        manifest['calculation_inputs'] = {str(p.relative_to(runtime)): sha256(p) for p in (runtime / 'data').rglob('*') if p.is_file()}
        manifest['code_sha256'] = {str(p.relative_to(runtime)): sha256(p) for p in runtime.rglob('*.py')}
        atomic_json(workspace / 'manifest.json', manifest)
        return runtime

    def _stage(self, runtime, stage, seed):
        if self.stage_executor is not None:
            return self.stage_executor(runtime, stage, seed)
        env = dict(os.environ, PYTHONPATH=str(runtime), DATABASE_URL='sqlite:///' + str(runtime / 'data/unused.db'))
        with (runtime.parent / (stage + '.log')).open('w') as log:
            completed = subprocess.run([sys.executable, '-m', 'services.pipeline_worker', stage, '--seed', str(seed)],
                                       cwd=runtime, env=env, stdout=log, stderr=subprocess.STDOUT)
        if completed.returncode:
            evidence = runtime / f'{stage}_result.json'
            safe = json.loads(evidence.read_text()).get('blocker') if evidence.exists() else None
            raise SourceValidationError(safe or f'{stage} stage failed; inspect its retained log.')

    def execute(self, token):
        workspace = self._workspace(token)
        with self._lock(workspace):
            result = self.result(token)
            if result['status'] != 'RUNNING':
                raise WorkspaceBusy('Reserve a validated calculation before execution.')
            try:
                self._validate(workspace)  # Recheck bytes after scheduling; no validation bypass.
                runtime = self._runtime(workspace)
                for stage in STAGES:
                    result['active_stage'] = stage
                    atomic_json(workspace / 'result.json', result)
                    self._stage(runtime, stage, result['seed'])
                    if stage == 'forecast':
                        result['forecast_status'] = 'READY'
                    if stage == 'simulation_validation':
                        result['validation_status'] = 'READY'
                    if stage == 'simulation':
                        result['simulation_status'] = 'READY'
                artifacts = {name: {'path': relative, 'sha256': sha256(runtime / relative)} for name, relative in ARTIFACTS.items()}
                summary = pd.read_csv(runtime / ARTIFACTS['run_summary'])
                hashes = summary.Demand_Workload_SHA256.dropna().unique()
                if len(hashes) != 1 or set(summary.Scenario) != {'CENTRALIZED', 'DECENTRALIZED'}:
                    raise SourceValidationError('Both scenarios must retain one verified demand workload hash.')
                recommendation = json.loads((runtime / ARTIFACTS['recommendation']).read_text())
                evaluation = json.loads((runtime / ARTIFACTS['evaluation']).read_text())
                reference_dir = runtime / 'data/outputs/simulation_inputs'
                result.update(status='READY', active_stage=None, simulation_artifacts=artifacts,
                    workload_hash=str(hashes[0]), recommendation_status=recommendation['status'],
                    recommendation=recommendation, evaluation_status=evaluation['evaluation_status'],
                    scoring_rule_version=evaluation['scoring_rule_version'], forecast_output_id=artifacts['forecast']['sha256'],
                    assumption_register_sha256=artifacts['assumptions']['sha256'],
                    reference_hashes={p.name: sha256(p) for p in reference_dir.glob('*.csv')}, blockers=[])
                if recommendation['status'] != 'READY':
                    result['warnings'].append('Calculation completed; recommendation retains its data/governance readiness limitations.')
                manifest = json.loads((workspace / 'manifest.json').read_text())
                manifest['output_artifacts'] = artifacts
                atomic_json(workspace / 'manifest.json', manifest)
            except Exception as exc:
                safe = str(exc).splitlines()[0][:500] if isinstance(exc, ValueError) else 'Calculation stage could not complete; inspect its retained log.'
                result.update(status='FAILED', blockers=[safe], persistence_occurred=False)
                if result.get('active_stage') == 'simulation_validation':
                    result['validation_status'] = 'NOT_READY'
            atomic_json(workspace / 'result.json', result)
            return result

    def calculate(self, token, seed=42):
        self.reserve(token, seed)
        return self.execute(token)

    def artifact(self, token, identifier):
        workspace = self._workspace(token)
        result = self.result(token)
        if result['status'] != 'READY' or identifier not in ARTIFACTS:
            raise WorkspaceNotFound('Completed artifact not found.')
        path = workspace / 'runtime' / ARTIFACTS[identifier]
        if path.is_symlink() or not path.is_file() or sha256(path) != result['simulation_artifacts'][identifier]['sha256']:
            raise SourceValidationError('Artifact checksum changed; download/persistence refused.')
        return path

    def persist(self, token, database_path, *, confirm_production=False):
        """Explicit activation on an allowed copy DB; publish both imports atomically.

        Direct importer production guards remain in force; imports always target
        an isolated copy. Production publication additionally requires explicit
        caller confirmation (the API also requires a server enable flag). The
        destination is server-owned, never a client filesystem path.
        """
        from database.import_manifest import checked_database_path, PRODUCTION_DATABASE
        from database.import_forecast_outputs import import_forecast_outputs
        from database.import_simulation_outputs import import_simulation_outputs
        workspace = self._workspace(token)
        requested = Path(database_path).resolve(strict=True)
        is_production = requested == PRODUCTION_DATABASE.resolve()
        if is_production and confirm_production is True:
            target = requested
        else:
            target = checked_database_path(database_path)
        with self._lock(workspace), (target.parent / (target.name + '.activation.lock')).open('a') as lock:
            _lock_file(lock, blocking=True)
            result = self.result(token)
            if result['status'] != 'READY':
                raise SourceValidationError('All calculation stages must succeed before activation.')
            if result['persistence_occurred']:
                return result
            paths = {key: self.artifact(token, key) for key in ARTIFACTS}
            with tempfile.TemporaryDirectory(prefix='medtek-activate-', dir=target.parent) as directory:
                copy = Path(directory) / 'activation.db'
                with closing(sqlite3.connect(target.as_uri() + '?mode=ro', uri=True)) as source, closing(sqlite3.connect(copy)) as destination:
                    # Renaming a live WAL-backed database is not a supported activation contract.
                    if source.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal':
                        raise SourceValidationError('Activation requires an offline, non-WAL copy database.')
                    source.backup(destination)
                # Reuse the existing registry migration on the isolated copy
                # if legacy production has not yet installed registry tables.
                # No existing run is modified; failure cannot publish the copy.
                from database.migrate_import_registry import migrate_import_registry
                migrate_import_registry(copy)
                archive = self.backend / 'runtime_archives' / token
                forecast_id = import_forecast_outputs(database_path=copy, selection_path=paths['forecast_selection'],
                    forecast_path=paths['forecast'], allocation_path=paths['demand'], archive_dir=archive)
                run_id = import_simulation_outputs(database_path=copy, forecast_run_id=forecast_id,
                    summary_path=paths['run_summary'], kpi_path=paths['kpis'], cost_path=paths['costs'],
                    demand_path=paths['demand'], archive_dir=archive)
                with closing(sqlite3.connect(copy)) as connection:
                    if connection.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or connection.execute('PRAGMA foreign_key_check').fetchall():
                        raise SourceValidationError('Activation copy failed database integrity validation.')
                os.replace(copy, target)
                if is_production:
                    from database.database import engine
                    engine.dispose()  # Fresh read sessions open the published DB.
            result.update(persistence_occurred=True, forecast_run_id=forecast_id, simulation_run_id=run_id)
            atomic_json(workspace / 'result.json', result)
            return result
