"""Scheduler-compatible, explicitly scoped automation. Default validation only."""
from pathlib import Path
import os,sys,json,argparse
C=Path(__file__).resolve().parents[1];sys.path.insert(0,str(C));from release_config import configuration;os.environ.update(configuration())
parser=argparse.ArgumentParser();parser.add_argument('--package-id',required=True);parser.add_argument('--input');parser.add_argument('--incoming');parser.add_argument('--mode',choices=['dry-run','validate','run'],default='validate');parser.add_argument('--forecast-request');parser.add_argument('--simulation-request');parser.add_argument('--recover-run-id');parser.add_argument('--attest-process-stopped',action='store_true');args=parser.parse_args()
from services.staging_settings import StagingSettings
from services.scenario_repository import ScenarioRepository
from compliance.pipeline import Pipeline
repo=ScenarioRepository(StagingSettings.from_env())
if args.recover_run_id:Pipeline(repo).recover(args.recover_run_id,attest_process_stopped=args.attest_process_stopped)
if args.incoming:
 if args.input:parser.error('Use either --input or --incoming')
 directory=Path(args.incoming)
 if not directory.is_absolute() or not directory.is_dir() or directory.is_symlink() or not any(directory.resolve().is_relative_to(p.resolve()) for p in repo.settings.input_roots):parser.error('Incoming directory must be allowlisted and absolute')
 results=[Pipeline(repo).run(package_id=args.package_id,input_path=p,mode=args.mode,forecast_request=json.loads(args.forecast_request) if args.forecast_request else None,simulation_request=json.loads(args.simulation_request) if args.simulation_request else None) for p in sorted(directory.glob('*.csv'))]
 print(json.dumps(results,indent=2));raise SystemExit(0 if all(r['status']=='COMPLETED' for r in results) else 2)
result=Pipeline(repo).run(package_id=args.package_id,input_path=args.input,mode=args.mode,forecast_request=json.loads(args.forecast_request) if args.forecast_request else None,simulation_request=json.loads(args.simulation_request) if args.simulation_request else None)
print(json.dumps(result,indent=2));raise SystemExit(0 if result['status']=='COMPLETED' else 2)
