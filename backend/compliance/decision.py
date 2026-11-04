"""Configurable, all-evidence scoring and conservative weight sensitivity."""
from copy import deepcopy
import math
from analytics.simulation.scoring_rules import manuscript_rule,WEIGHTS,DIRECTIONS
from analytics.simulation.weighted_evaluation import _normalization
from services.staging_settings import StagingError
from services.scenario_repository import identity
REQUIRED=set(WEIGHTS)
BINDINGS=['package_id','workload_id','scope_id','metric_version','period','reference_bundle_id','code_sha256','environment_sha256','seed']

def policy(weights=None,*,scales=None):
 weights=WEIGHTS.copy() if weights is None else weights
 if set(weights)!=REQUIRED or any(type(v) not in {int,float} or not math.isfinite(v) or v<=0 for v in weights.values()) or not math.isclose(sum(weights.values()),100.,abs_tol=1e-9):raise StagingError('DECISION_WEIGHTS','All seven positive finite weights summing to100 required.')
 p=manuscript_rule();p['status']='PENDING_APPROVAL';p['notes']='Configurable business proposal; original weights are not implicitly approved.'
 for item in p['items']:
  item['weight']=weights[item['kpi_code']]
  if scales:
   if set(scales)!=REQUIRED:raise StagingError('DECISION_SCALES','All seven fixed scale definitions required.')
   definition=scales[item['kpi_code']]
   if set(definition)-{'normalization_method','normalization_parameters','normalization_status','normalization_provenance'}:raise StagingError('DECISION_SCALES','Scales cannot override criterion identity or direction.')
   item.update(deepcopy(definition))
 p['policy_id']=identity(p);return p

def compare(left,right,rule,*,margin_threshold=None,weight_sets=None):
 if margin_threshold is not None and (type(margin_threshold) not in {float,int} or not math.isfinite(margin_threshold) or margin_threshold<0):raise StagingError('DECISION_MARGIN','Finite explicit nonnegative margin required.')
 out={'status':'NOT_READY','recommended_network':None,'scores':None,'sensitivity':[],'limitations':[],'overlap_warning':'Shared service outcomes may receive double emphasis; no automatic weight approval.'}
 if any(left.get(k) is None or left.get(k)!=right.get(k) for k in BINDINGS) or left.get('network')!='CENTRALIZED' or right.get('network')!='DECENTRALIZED':out['limitations'].append('INCOMPATIBLE_LINEAGE');return out
 if left.get('status')!='COMPLETE' or right.get('status')!='COMPLETE':out['limitations'].append('PROVISIONAL_OR_UNAVAILABLE_EVIDENCE');return out
 items=rule.get('items',[])
 if len(items)!=7 or {i.get('kpi_code') for i in items}!=REQUIRED or any(i.get('direction')!=DIRECTIONS.get(i.get('kpi_code')) for i in items):raise StagingError('DECISION_DEFINITIONS','Exactly seven unique criteria with supported directions required.')
 weights={i['kpi_code']:i['weight'] for i in items};policy(weights) # validate independently configurable weights
 scores=[];normalized=[]
 for result in [left,right]:
  values=result.get('metrics',{});norm={}
  if set(values)!=REQUIRED:out['limitations'].append('ALL_SEVEN_REQUIRED');return out
  for item in rule['items']:
   value=values[item['kpi_code']];fn,status,reason=_normalization(item,rule)
   if type(value) not in {int,float} or not math.isfinite(value) or value<0 or (item['kpi_code'] not in {'TOTAL_LOGISTICS_COST','LEAD_TIME'} and value>100) or not fn:
    out['limitations'].append(reason or 'INVALID_METRIC');return out
   norm[item['kpi_code']]=fn(value)
  scores.append(sum(norm[k]*weights[k]/100 for k in REQUIRED));normalized.append(norm)
 out['scores']=dict(zip(['CENTRALIZED','DECENTRALIZED'],scores));difference=scores[1]-scores[0]
 out['status']='CONDITIONAL';out['score_difference']=difference
 if abs(difference)<=1e-6:out['limitations'].append('TIE')
 elif margin_threshold is None:out['limitations'].append('MATERIAL_DIFFERENCE_THRESHOLD_NOT_APPROVED')
 elif abs(difference)<=margin_threshold:out['limitations'].append('MARGINAL_DIFFERENCE')
 else:out['relative_direction']='DECENTRALIZED' if difference>0 else 'CENTRALIZED'
 for w in weight_sets or []:
  policy(w);ss=[sum(n[k]*w[k]/100 for k in REQUIRED) for n in normalized];out['sensitivity'].append({'weights':w,'scores':ss,'difference':ss[1]-ss[0],'evidence_status':'WHAT_IF_NOT_APPROVAL'})
 # Final acceptance intentionally separate; pure evidence comparison never activates a network.
 out['limitations'].append('MODEL_AND_WEIGHT_ASSUMPTIONS_REQUIRE_RECORDED_ACCEPTANCE')
 return out

def compare_saved_result(repo,result_id,rule,*,margin_threshold=None,weight_sets=None):
 from services.staging_result_repository import StagingResultRepository
 from services.staging_dss_service import kpi_contract
 r=StagingResultRepository(repo).get(result_id)
 pairs=[]
 for n in r['networks']:
  ks={k['code']:k for k in kpi_contract(n['kpis'])}
  bindings={k:r.get(k) for k in BINDINGS};bindings.update(metric_version=r.get('metric_definition_version'),period=n.get('horizon_days'))
  ready=all(ks.get(k,{}).get('status')=='READY' and ks[k]['value'] is not None for k in REQUIRED)
  pairs.append(dict(bindings,network=n['network'],status='COMPLETE' if ready else 'UNAVAILABLE',metrics={k:ks.get(k,{}).get('value') for k in REQUIRED}))
 by={n['network']:n for n in pairs}
 return dict(compare(by['CENTRALIZED'],by['DECENTRALIZED'],rule,margin_threshold=margin_threshold,weight_sets=weight_sets),result_id=result_id,package_id=r['package_id'],workload_id=r['workload_id'])
