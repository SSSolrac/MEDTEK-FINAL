"""Explicit isolated initializer/server. No model fitting or company execution."""
from pathlib import Path
import os,sys,argparse,json,shutil,hashlib
B=Path(__file__).resolve().parents[1];sys.path.insert(0,str(B))
from release_config import configuration
parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','serve','test']);parser.add_argument('--port',type=int,default=8017);parser.add_argument('--private-release');args=parser.parse_args()
if args.private_release:os.environ['MEDTEK_PRIVATE_RELEASE_ROOT']=args.private_release
os.environ.update(configuration());os.environ['MEDTEK_STAGING_EXECUTION_ENABLED']='0';os.environ['PYTHONDONTWRITEBYTECODE']='1'
for key in ['DATABASE_URL','MEDTEK_ALLOW_PRODUCTION_ACTIVATION','MEDTEK_ACTIVATION_DATABASE']:os.environ.pop(key,None)
from services.staging_settings import StagingSettings
settings=StagingSettings.from_env()
if args.action=='init':
 from database.migrate_staging_schema import initialize
 if settings.root.exists() and any(settings.root.iterdir()):raise SystemExit('Refusing to overwrite nonempty governed state')
 private=os.getenv('MEDTEK_PRIVATE_RELEASE_ROOT')
 if private:
  private=Path(private).resolve();manifest=private/'RESEARCH_RELEASE_SHA256.csv'
  import csv
  if not manifest.is_file():raise SystemExit('Verified private research-release manifest required')
  for row in csv.DictReader(manifest.open()):
   p=(private/row['Path']).resolve()
   if not p.is_relative_to(private) or hashlib.sha256(p.read_bytes()).hexdigest()!=row['SHA256']:raise SystemExit('Private release integrity failure')
  shutil.copytree(private/'seed/state',settings.root,dirs_exist_ok=True)
 else:initialize(settings)
 (B/'test-runs').mkdir(exist_ok=True);(B/'evidence').mkdir(exist_ok=True)
 (B/'staging-config.json').write_text(json.dumps(configuration(),indent=2))
 if private:
  p=private/'server/evidence/REGISTERED_PACKAGES.json'
  if p.is_file():shutil.copyfile(p,B/'evidence/REGISTERED_PACKAGES.json')
 print('Initialized isolated state. Execution disabled. No official scenario selected.')
elif args.action=='serve':
 # Explicit miniature opt-in is separate from permanently disabled company execution.
 os.environ.setdefault('MEDTEK_WHATIF_FIXTURES_ENABLED','0')
 import uvicorn
 uvicorn.run('api.staging_main:create_app',factory=True,host='127.0.0.1',port=args.port)
else:
 from tests.staging_safe_suite import main
 main()
