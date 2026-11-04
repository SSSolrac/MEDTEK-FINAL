"""Explicit base-unit incoming contract; no inferred quantities or deduplication IDs."""
import csv,io,json,math
from datetime import date
from collections import defaultdict
from services.scenario_repository import canonical,identity,digest
from services.staging_settings import StagingError
from compliance.marts import closing_connection
FIELDS={'record_id','invoice_date','product_id','base_qty','base_uom','region','eligible'}
class Warehouse:
 def __init__(self,root):
  from services.staging_settings import clean_path
  self.root=clean_path(root);self.root.mkdir(parents=True,exist_ok=True);self.path=clean_path(self.root/'warehouse.db',within=self.root)
  with closing_connection(self.path) as c:c.executescript('CREATE TABLE IF NOT EXISTS imports(hash TEXT PRIMARY KEY,raw BLOB NOT NULL);CREATE TABLE IF NOT EXISTS facts(id TEXT PRIMARY KEY,body TEXT NOT NULL,source_hash TEXT NOT NULL);CREATE TABLE IF NOT EXISTS quarantined(source_hash TEXT,row_number INTEGER,body TEXT,reason TEXT,PRIMARY KEY(source_hash,row_number));')
 def validate(self,raw):
  reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
  if len(reader.fieldnames or [])!=len(FIELDS) or set(reader.fieldnames or [])!=FIELDS:raise StagingError('INGEST_SCHEMA','Explicit record/date/product/base_qty/base_uom/region/eligible columns required.')
  valid=[];rejected=[];seen=set()
  for i,row in enumerate(reader,2):
   if None in row:raise StagingError('INGEST_SCHEMA','Unexpected extra CSV values.')
   try:
    row={k:v.strip() for k,v in row.items()};day=date.fromisoformat(row['invoice_date']);q=float(row['base_qty'])
    if not math.isfinite(q) or q<0 or not all(row[k] for k in ['record_id','product_id','base_uom']) or row['eligible'].lower() not in {'true','false'}:raise ValueError('invalid quantity, identity, unit or eligibility')
    row.update(invoice_date=day.isoformat(),base_qty=q,eligible=row['eligible'].lower()=='true',region=row['region'] or 'UNKNOWN_REGION')
    if row['record_id'] in seen:raise StagingError('INGEST_DUPLICATE','Repeated business record ID within input.')
    seen.add(row['record_id']);valid.append(row)
   except (ValueError,AttributeError,TypeError) as exc:
    if isinstance(exc,StagingError):raise
    rejected.append({'row_number':i,'source':row,'reason':str(exc)})
  return valid,rejected
 def ingest(self,raw):
  rows,rejected=self.validate(raw);key=digest(raw)
  with closing_connection(self.path) as c:
   c.execute('BEGIN IMMEDIATE')
   if c.execute('SELECT 1 FROM imports WHERE hash=?',(key,)).fetchone():return {'source_hash':key,'status':'UNCHANGED','accepted':len(rows),'quarantined':len(rejected)}
   for row in rows:
    old=c.execute('SELECT body FROM facts WHERE id=?',(row['record_id'],)).fetchone()
    if old and old[0]!=canonical(row):raise StagingError('CORRECTION_APPROVAL_REQUIRED','Changed business record requires an explicit correction version; original preserved.',409)
    c.execute('INSERT OR IGNORE INTO facts VALUES(?,?,?)',(row['record_id'],canonical(row),key))
   for row in rejected:c.execute('INSERT INTO quarantined VALUES(?,?,?,?)',(key,row['row_number'],canonical(row['source']),row['reason']))
   # Reuse the existing pure SQLite historical-mart writer with an explicit new connection.
   from compliance.legacy_sales_datamart import ensure_schema,insert_facts,FactRow
   ensure_schema(c)
   facts=[FactRow(fact_id=r['record_id'],source_key=key,invoice_date=r['invoice_date'],product_id=r['product_id'],quantity_base=str(r['base_qty']),region=r['region'],subcategory='Unclassified',forecast_eligible=int(r['eligible']),missing_region=int(r['region']=='UNKNOWN_REGION'),interco=int(r['region']=='INTERCO'),unclassified_category=1) for r in rows]
   insert_facts(c,facts)
   c.execute('INSERT INTO imports VALUES(?,?)',(key,raw))
  return {'source_hash':key,'status':'IMPORTED','accepted':len(rows),'quarantined':len(rejected)}
 def historical(self):
  with closing_connection(self.path) as c:rows=[json.loads(r[0]) for r in c.execute('SELECT body FROM facts ORDER BY id')];sources=[r[0] for r in c.execute('SELECT hash FROM imports ORDER BY hash')]
  groups=defaultdict(list)
  for row in rows:
   if row['eligible']:groups[(row['invoice_date'][:7],row['product_id'],row['base_uom'],row['region'])].append(row['base_qty'])
  return [dict(zip(['month','product_id','base_uom','region'],k),quantity=math.fsum(v)) for k,v in sorted(groups.items())],sources
