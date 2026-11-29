"""Fixed local launch helper; never starts official app or changes production env."""
from pathlib import Path
import os,json,sys
S=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S))
from release_config import configuration
config=configuration()
os.environ.update(config);os.environ['PYTHONDONTWRITEBYTECODE']='1'
os.environ.pop('MEDTEK_ALLOW_PRODUCTION_ACTIVATION',None);os.environ.pop('MEDTEK_ACTIVATION_DATABASE',None);os.environ.pop('DATABASE_URL',None)
sys.path.insert(0,str(S))
if len(sys.argv)>1 and sys.argv[1]=='test':
    from tests.staging_safe_suite import main
    main()
elif len(sys.argv)>1 and sys.argv[1]=='serve':
    import uvicorn
    uvicorn.run('api.staging_main:create_app',factory=True,host='127.0.0.1',port=8001)
else:raise SystemExit('Usage: python tools/staging.py [test|serve]')
