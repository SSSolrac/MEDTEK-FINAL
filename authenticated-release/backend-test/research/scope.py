"""Reproducible scope analysis; all partitions use the frozen regional ledger."""
import json, math,copy,threading,os
import pandas as pd
from pathlib import Path
from governed.adapter import Adapter,read,sha,identity
from governed.service import PACKAGE,ROOT

def _compute():
 adapter=Adapter(PACKAGE)
 ts={s:adapter.load('CENTRALIZED',s) for s in ['FLOW549','COSTED476']}
 for scope,t in ts.items():
  other=adapter.load('DECENTRALIZED',scope)
  if t.lineage['engine_demand_sha256']!=other.lineage['engine_demand_sha256']:raise ValueError('NETWORK_DEMAND_MISMATCH')
 full=read(PACKAGE/'inputs/FULL_DEMAND_LEDGER.csv');forecast=read(PACKAGE/'inputs/SCENARIO_A_FORECAST.csv')
 mapping=json.loads((Path(os.getenv('MEDTEK_PRESENTATION_CONFIG',str(ROOT/'.private/presentation-config.json')))).read_text()).get('category_mapping',{})
 totals=forecast.groupby('Product_ID').Forecast_Qty.sum();source=math.fsum(forecast.Forecast_Qty)
 refinement=read(PACKAGE/'PRODUCT_SCOPE_REFINEMENT.csv').set_index('Product_ID');master=read(PACKAGE/'inputs/references/master.csv')
 if set(refinement.index)!=set(totals.index) or refinement.index.duplicated().any():raise ValueError('REFINEMENT_UNIVERSE_MISMATCH')
 acc={s:read(PACKAGE/('inputs/'+s+'_FULL_ACCOUNTING.csv')) for s in ts}
 dispositions=full.groupby('Product_ID').Candidate_Disposition.agg(lambda x:';'.join(sorted(set(x)))).to_dict()
 scoped_quantities={scope:t.demand.groupby('Product_ID').Regional_Forecast_Qty.agg(lambda x:math.fsum(x)).to_dict() for scope,t in ts.items()}
 master_groups={sku:g for sku,g in master.groupby('Product_ID')}
 rows=[]
 for sku,q in totals.items():
  meta=mapping.get(sku);category=meta if isinstance(meta,str) else None
  row=dict(product_id=sku,category=category,forecast_quantity=float(q),physical_dispositions=dispositions[sku])
  r=refinement.loc[sku];matches=master_groups.get(sku,master.iloc[:0]);row.update(master_rows=len(matches),identity_status='MISSING' if matches.empty else 'MULTIPLE_ROWS_REQUIRES_UNIT_SPECIFIC_JOIN' if len(matches)>1 else 'PRESENT',base_uoms=r.Base_UOMs,base_uom_status='SINGLE_RECORDED_UNIT' if len(json.loads(r.Base_UOMs))==1 else 'UNAVAILABLE_OR_MULTIPLE',cost_ready=bool(r.Cost_Ready),weight_ready=bool(r.Weight_Ready),cost_provenance=str(r.Cost_Provenance),geographic_quantity=float(r.Geographic_Quantity),interco_quantity=float(r.INTERCO_Quantity),unknown_region_quantity=float(r.Unknown_Region_Quantity),exclusion_reason=str(r.Reason))
  for s,t in ts.items():
   p=t.products.get(sku);qty=scoped_quantities[s].get(sku,0.)
   row.update({s+'_member':sku in t.products,s+'_quantity':qty,s+'_base_uom':p.get('Base_UOM') if p else None,s+'_cost':p.get('Unit_Cost_PHP') if p else None,s+'_weight_kg':p.get('Unit_Weight_KG') if p else None,s+'_complement':float(q)-qty})
  rows.append(row)
 if len(rows)!=758:raise ValueError('UNIVERSE_LOSS')
 def group(field):
  out=[];f=full.copy()
  if field=='category':f[field]=f.Product_ID.map({x['product_id']:x['category'] or 'UNAVAILABLE_CATEGORY' for x in rows})
  for label,g in f.groupby(field,dropna=False):
   indexes=g.index;den=math.fsum(g.Regional_Forecast_Qty);record=dict(label=str(label),full_quantity=den,full_products=g.Product_ID.nunique())
   for s,a in acc.items():
    mask=a.loc[indexes,'Proposed_Scope_Member'];q=math.fsum(g.loc[mask.to_numpy(),'Regional_Forecast_Qty']);record[s]=dict(quantity=q,coverage_pct=None if den==0 else 100*q/den,denominator='ALL_FORECAST_QUANTITY_WITH_THIS_LABEL_INCLUDING_NON_GEOGRAPHIC')
   out.append(record)
  return out
 monthly=[]
 for month,g in full.groupby(full.Forecast_Week.str[:7]):
  r=dict(month=month,full_quantity=math.fsum(g.Regional_Forecast_Qty))
  for s,a in acc.items():r[s]=math.fsum(g.loc[a.loc[g.index,'Proposed_Scope_Member'].to_numpy(),'Regional_Forecast_Qty'])
  monthly.append(r)
 scopes={}
 for s,t in ts.items():
  q=t.accounting['proposed_quantity'];weights=t.demand.groupby('Product_ID').Regional_Forecast_Qty.sum().sort_values(ascending=False)
  scopes[s]=dict(products=len(t.products),quantity=q,quantity_coverage_pct=100*q/source,product_coverage_pct=100*len(t.products)/758,complement=source-q,network_demand_hash=t.lineage['engine_demand_sha256'],hhi=math.fsum((float(v)/q)**2 for v in weights),top10_quantity_share_pct=100*math.fsum(weights.head(10))/q,approved=False)
 result=dict(schema='RESEARCH_SCOPE_V1',source_products=758,source_records=len(forecast),source_quantity=source,rows=rows,scopes=scopes,regions=group('Region'),categories=group('category'),monthly=monthly,source_hashes={'forecast':sha(PACKAGE/'inputs/SCENARIO_A_FORECAST.csv'),'ledger':sha(PACKAGE/'inputs/FULL_DEMAND_LEDGER.csv'),'categories':sha(Path(os.getenv('MEDTEK_PRESENTATION_CONFIG',str(ROOT/'.private/presentation-config.json')))),'refinement':sha(PACKAGE/'PRODUCT_SCOPE_REFINEMENT.csv'),'master':sha(PACKAGE/'inputs/references/master.csv')},limitations=['Scope applies only to Scenario A; B has no prepared scope.','Quantity mixes SKU base units: not physical volume, weight or economic representativeness.','Category labels use existing presentation mapping; unavailable labels retained.','INTERCO/unknown quantities overlap physical exclusions; partitions are never added twice.','HHI and top10 describe quantity concentration, not statistical representativeness.'])
 for s,x in scopes.items():
  if abs(math.fsum(r[s+'_quantity']+r[s+'_complement'] for r in rows)-source)>1e-7:raise ValueError('SCOPE_ACCOUNTING_LOSS')
 result['analysis_id']=identity(result);return result

_CACHE={}
_LOCK=threading.RLock()
def analyze():
 # Cache only after revalidating every frozen preparation byte on every request.
 # Cold concurrent inspections coalesce; callers receive detached dictionaries.
 with _LOCK:
  manifest=PACKAGE/'PREPARATION_MANIFEST.json'
  if sha(manifest)!='13a01408000b0ba8a8f4ce81c2f6db4880962629f0b4f636ceb01aebb6bc53d4':raise ValueError('PREPARATION_MANIFEST_CHANGED')
  def verify():
   for x in json.loads(manifest.read_text())['files']:
    p=(PACKAGE/x['path']).resolve()
    if not p.is_relative_to(PACKAGE.resolve()) or sha(p)!=x['sha256']:raise ValueError('SCOPE_SOURCE_CHANGED:'+x['path'])
  verify();key=sha(Path(os.getenv('MEDTEK_PRESENTATION_CONFIG',str(ROOT/'.private/presentation-config.json'))))
  if key not in _CACHE:
   result=_compute();verify();_CACHE.clear();_CACHE[key]=result
  return copy.deepcopy(_CACHE[key])
