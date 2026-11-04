"""Five independently versioned, atomic logical marts with explicit dependencies."""
from contextlib import closing
from pathlib import Path
import sqlite3,json,hashlib,math
from services.scenario_repository import canonical,identity
from services.staging_settings import clean_path,StagingError
NAMES={'historical','forecasting','simulation','kpi','dss'}
KEYS={'historical':('month','product_id','base_uom','region'),'forecasting':('Product_ID','Forecast_Week'),
      'simulation':('product_id','week','region'),'kpi':('network','code'),'dss':('network',)}
ALLOWED={'historical':set(),'forecasting':set(),'simulation':{'forecasting'},'kpi':{'simulation'},'dss':{'kpi'}}

class MartStore:
 def __init__(self,root):
  self.root=clean_path(Path(root));self.root.mkdir(parents=True,exist_ok=True);self.path=clean_path(self.root/'marts.db',within=self.root)
  with self.db() as c:
   c.executescript('''CREATE TABLE IF NOT EXISTS publications(name TEXT NOT NULL,version TEXT NOT NULL,manifest TEXT NOT NULL,PRIMARY KEY(name,version));
CREATE TABLE IF NOT EXISTS rows(name TEXT NOT NULL,version TEXT NOT NULL,row_key TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(name,version,row_key),FOREIGN KEY(name,version) REFERENCES publications(name,version));''')
 def db(self):
  return closing_connection(self.path)
 def publish(self,name,records,*,lineage,dependencies=None,fail_after=None):
  self._name(name);dependencies=dependencies or {};rows=list(records)
  if not isinstance(lineage,dict) or not lineage.get('source_hashes'):raise StagingError('MART_LINEAGE','Source identities required.')
  if set(dependencies)-ALLOWED[name]:raise StagingError('MART_DEPENDENCY','Invalid refresh dependency.')
  if name in {'forecasting','simulation','kpi','dss'} and not lineage.get('package_id'):raise StagingError('MART_LINEAGE','Explicit package identity required.')
  if name in {'simulation','kpi','dss'} and not (lineage.get('workload_id') or lineage.get('candidate_id')):raise StagingError('MART_LINEAGE','Workload/candidate identity required.')
  keys=[]
  for row in rows:
   if any(k not in row or row[k] is None for k in KEYS[name]):raise StagingError('MART_PRIMARY_KEY','Missing mart key.')
   quantity_field={'historical':'quantity','forecasting':'Forecast_Qty','simulation':'quantity'}.get(name)
   if quantity_field:
    v=row.get(quantity_field)
    if type(v) not in {int,float} or not math.isfinite(v) or v<0:raise StagingError('MART_QUANTITY','Finite nonnegative source quantity required.')
   if name=='kpi':
    if row.get('status') not in {'READY','NOT_READY','UNAVAILABLE','PROVISIONAL'}:raise StagingError('MART_METRIC','Explicit KPI readiness required.')
    v=row.get('value')
    if v is not None and (type(v) not in {int,float} or not math.isfinite(v) or v<0):raise StagingError('MART_METRIC','Invalid metric value.')
   keys.append(canonical([row[k] for k in KEYS[name]]));canonical(row)
  if len(keys)!=len(set(keys)):raise StagingError('MART_DUPLICATE','Duplicate mart key.')
  ordered=[row for _,row in sorted(zip(keys,rows))]
  body={'name':name,'contract_version':'COMPLIANCE_MART_V1','lineage':lineage,'dependencies':dependencies,'row_count':len(rows),'payload_sha256':identity(ordered)}
  version=identity(body)
  with self.db() as c:
   c.execute('BEGIN IMMEDIATE')
   for dep,ver in dependencies.items():
    found=c.execute('SELECT manifest FROM publications WHERE name=? AND version=?',(dep,ver)).fetchone()
    if not found:raise StagingError('MART_DEPENDENCY','Missing explicit dependency version.',409)
    parent=json.loads(found[0])['lineage']
    if parent.get('package_id')!=lineage.get('package_id'):raise StagingError('MART_LINEAGE','Cross-package dependency rejected.',409)
    if dep in {'simulation','kpi'} and any(parent.get(k)!=lineage.get(k) for k in ['workload_id','candidate_id']):raise StagingError('MART_LINEAGE','Cross-workload dependency rejected.',409)
   if c.execute('SELECT 1 FROM publications WHERE name=? AND version=?',(name,version)).fetchone():return self.get(name,version)
   c.execute('INSERT INTO publications VALUES(?,?,?)',(name,version,canonical(body)))
   for i,(key,row) in enumerate(zip(keys,rows)):
    c.execute('INSERT INTO rows VALUES(?,?,?,?)',(name,version,key,canonical(row)))
    if fail_after is not None and i>=fail_after:raise RuntimeError('Injected atomic-publication failure')
  return dict(body,version=version)
 def _name(self,name):
  if name not in NAMES:raise StagingError('MART_NAME','Unknown output mart.',404)
 def versions(self,name):
  self._name(name)
  with self.db() as c:return [r[0] for r in c.execute('SELECT version FROM publications WHERE name=? ORDER BY version',(name,))]
 def get(self,name,version,offset=0,limit=100):
  self._name(name)
  with self.db() as c:
   r=c.execute('SELECT manifest FROM publications WHERE name=? AND version=?',(name,version)).fetchone()
   if not r:raise StagingError('MART_NOT_FOUND','No published output for requested version.',404)
   body=json.loads(r[0]);allrows=[json.loads(r[0]) for r in c.execute('SELECT body FROM rows WHERE name=? AND version=? ORDER BY row_key',(name,version))]
  if identity(body)!=version or identity(allrows)!=body['payload_sha256']:raise StagingError('MART_TAMPER','Mart content changed.',409)
  result=dict(body,version=version,offset=offset,limit=limit,records=allrows[offset:offset+limit])
  if name=='forecasting':
   from research.evidence import status,HASHES
   scenario=next((k for k,v in HASHES.items() if v in body['lineage'].get('source_hashes',[])),None)
   result['forecast_evidence']=status(scenario) if scenario else {'status':'UNAVAILABLE_UNREGISTERED_EVIDENCE_CONTRACT'}
  return result

class closing_connection:
 def __init__(self,path):self.path=path
 def __enter__(self):
  self.c=sqlite3.connect(self.path,timeout=30);self.c.execute('PRAGMA foreign_keys=ON');return self.c
 def __exit__(self,typ,value,tb):
  try:
   if typ:self.c.rollback()
   else:self.c.commit()
  finally:self.c.close()
