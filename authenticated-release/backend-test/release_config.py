"""Portable governed configuration. Private evidence stays outside version control."""
from pathlib import Path
import os,json

def configuration(workspace=None):
 repo=Path(workspace).resolve() if workspace else Path(__file__).resolve().parents[1]
 private=Path(os.environ['MEDTEK_PRIVATE_RELEASE_ROOT']).expanduser().resolve() if os.getenv('MEDTEK_PRIVATE_RELEASE_ROOT') else repo/'.private/release'
 state=Path(os.getenv('MEDTEK_STAGING_ROOT',str(repo/'.local/governed/state'))).expanduser().resolve() if workspace is None else repo/'.local/governed/state'
 sources=[str(private),str(repo/'.private')]
 old=private/'server/staging-config.json'
 if old.is_file():sources+=json.loads(old.read_text()).get('MEDTEK_STAGING_INPUT_ROOTS','').split(os.pathsep)
 extra=os.getenv('MEDTEK_STAGING_INPUT_ROOTS')
 if extra:sources+=extra.split(os.pathsep)
 return dict(MEDTEK_STAGING_ROOT=str(state),MEDTEK_STAGING_DATABASE_URL='sqlite:///'+str(state/'catalog.db'),MEDTEK_SCENARIO_CATALOG=str(state/'catalog.db'),MEDTEK_STAGING_INPUT_ROOTS=os.pathsep.join(dict.fromkeys(filter(None,sources))),MEDTEK_STAGING_EXECUTION_ENABLED='0',MEDTEK_PRIVATE_PACKAGE_ROOT=str(private/'experiment-package'),MEDTEK_PRESENTATION_CONFIG=str(private/'presentation-config.json'))
