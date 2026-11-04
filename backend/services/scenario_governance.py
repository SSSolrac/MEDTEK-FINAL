"""D16/D20/D21: immutable proposals and recorded evidence; no API self-approval."""
import json
from services.scenario_repository import identity,canonical
from services.staging_settings import StagingError
from services.scenario_package import frame
from services.saved_forecast_service import SavedForecastService
from services.scenario_readiness import validate_ledger
from services.scenario_workload_service import ScenarioWorkloadService
from services.scenario_preflight import preflight

class ScenarioGovernance:
    def __init__(self,repo):self.repo=repo
    def scope_request(self,candidate_id,decisions=None):
        c=ScenarioWorkloadService(self.repo).candidate(candidate_id)
        scope=json.loads(self.repo.artifact(c['scope_artifact']).read_text())
        products=json.loads(self.repo.artifact(c['products_artifact']).read_text());info={p['Product_ID']:p for p in products}
        expected={r['Product_ID']+'|'+r['Region']:r for r in scope['scope_records']}
        decisions=decisions or {k:{'disposition':'HOLD','reason':'Awaiting explicit scope decision'} for k in expected}
        if set(decisions)!=set(expected):raise StagingError('SCOPE_COVERAGE','Every product-region bucket needs an explicit disposition; no silent intersection.')
        normalized={}
        for key,d in sorted(decisions.items()):
            if set(d)!={'disposition','reason'} or d['disposition'] not in {'INCLUDE','EXCLUDE','HOLD'} or not isinstance(d['reason'],str) or not d['reason'].strip():
                raise StagingError('SCOPE_DECISION','Each disposition needs a nonempty reason; quantitative overrides are forbidden.')
            row=expected[key];p=info[row['Product_ID']]
            if d['disposition']=='INCLUDE' and (row['Candidate_Disposition']!='PHYSICAL_CANDIDATE_PENDING_APPROVAL' or p['master_rows']!=1):
                raise StagingError('SOURCE_HOLD','Unknown identity/unit/inventory or ambiguous master cannot be overridden by approval.',409,{'bucket':key})
            normalized[key]={'disposition':d['disposition'],'reason':d['reason'].strip()}
        body={'schema_version':2,'kind':'SCOPE_AND_EXISTING_MODEL','candidate_id':candidate_id,'package_id':c['package_id'],'policy_id':c['policy_id'],
              'reference_bundle_id':c['reference_bundle_id'],'scope_id':c['scope_id'],'decisions':normalized,'status':'PENDING',
              'required_signoffs':['DATA_OWNER','ADVISER'],'signoff_conflict':'HUB_MAP_APPROVED_VERSUS_TRACKER_PENDING_REQUIRES_EXPLICIT_RESOLUTION',
              'assumptions':['FIXED_EXISTING_REFERENCES','AVAILABLE_WEEK_MEAN','SYNTHETIC_INITIAL_STOCK','GEOGRAPHIC_MODE_PROXY','HISTORICAL_SHARES_NO_RENORMALIZATION','EXISTING_STOCKING_AND_MANILA_FALLBACK']}
        key=self.repo.put('approval_request',body)
        return dict(body,request_id=key)

    def rule_request(self,candidate_id,rule_path=None):
        from analytics.simulation.scoring_rules import manuscript_rule
        c=ScenarioWorkloadService(self.repo).candidate(candidate_id)
        rule=manuscript_rule();source_artifact=None
        if rule_path is not None:
            from analytics.simulation.weighted_evaluation import validate_rule,_normalization
            raw=self.repo.settings.source(rule_path).read_bytes()
            try:rule=validate_rule(json.loads(raw))
            except (ValueError,TypeError,KeyError) as exc:raise StagingError('RULE_SCHEMA','Approved-source rule must preserve all existing criteria and weights.') from exc
            if any(_normalization(item,rule)[1]!='READY' for item in rule['items']):
                raise StagingError('NORMALIZATION_NOT_CONFIGURED','Only explicitly supplied valid fixed reference scales can be proposed; no inferred bounds.',409)
            source_artifact=self.repo.blob(raw)
        body={'schema_version':2,'kind':'SCORING_RULE','candidate_id':candidate_id,'package_id':c['package_id'],'policy_id':c['policy_id'],
              'reference_bundle_id':c['reference_bundle_id'],'scope_id':c['scope_id'],'status':'PENDING','rule':rule,
              'rule_sha256':identity(rule),'source_rule_artifact':source_artifact,'normalization_status':'PENDING_SIGNOFF' if source_artifact else 'NOT_CONFIGURED','required_signoffs':['ADVISER'],
              'numerical_blockers':['STRICT_TLC_UNAVAILABLE','RESOURCE_CAPACITY_UNAVAILABLE'],'holding_rate_application':'UNCHANGED_UNAPPLIED_UNLESS_SEPARATELY_APPROVED'}
        for previous in self.repo.list('rule_request'):
            if previous['rule']['scoring_rule_version']==rule['scoring_rule_version'] and previous['rule_sha256']!=body['rule_sha256']:
                raise StagingError('RULE_REVISION_CONFLICT','Changed scoring content requires a new rule version.',409)
        key=self.repo.put('rule_request',body);return dict(body,request_id=key)

    def request(self,key,kind='approval_request'):
        b=self.repo.get(kind,key)
        records=[r for r in self.repo.list('recorded_approval') if r['request_id']==key]
        return dict(b,request_id=key,recorded_signoff_roles=sorted({r['role'] for r in records}),
                    approval_process_status='PENDING' if set(b['required_signoffs'])-set(r['role'] for r in records) else 'RECORDS_PRESENT_REVALIDATION_REQUIRED')

    def record_signoff(self,path,*,attest_recorded=False):
        """Administrative evidence import only; no inference from APPROVED filenames."""
        if attest_recorded is not True:raise StagingError('ATTESTATION_REQUIRED','Operator must attest that this is an existing recorded signoff.',409)
        raw=self.repo.settings.source(path).read_bytes()
        try:doc=json.loads(raw)
        except (ValueError,TypeError) as exc:raise StagingError('SIGNOFF_SCHEMA','Signoff must be JSON.') from exc
        fields={'request_id','request_kind','role','approver','decision','evidence_artifact_ids','conflict_resolution','accepted_assumptions'}
        if set(doc)!=fields or doc['request_kind'] not in {'approval_request','rule_request'} or doc['decision']!='APPROVED':
            raise StagingError('SIGNOFF_SCHEMA','Recorded signoff must match the explicit approval schema.')
        req=self.repo.get(doc['request_kind'],doc['request_id'])
        if doc['role'] not in req['required_signoffs'] or not isinstance(doc['approver'],str) or not doc['approver'].strip():
            raise StagingError('SIGNOFF_ROLE','An identified required signoff role is necessary.')
        if not isinstance(doc['evidence_artifact_ids'],list) or not doc['evidence_artifact_ids']:raise StagingError('SIGNOFF_EVIDENCE','Source evidence is required.')
        for a in doc['evidence_artifact_ids']:self.repo.artifact(a)
        if doc['request_kind']=='approval_request':
            if set(doc['accepted_assumptions'])!=set(req['assumptions']) or not isinstance(doc['conflict_resolution'],str) or not doc['conflict_resolution'].strip():
                raise StagingError('SIGNOFF_LIMITS','Existing assumptions and the signoff conflict must be addressed explicitly.')
        else:
            # Request remains pending normalization; an approval label cannot fill scales.
            if req['rule']['status']!='APPROVED':raise StagingError('NORMALIZATION_NOT_CONFIGURED','No approved fixed scales exist in this request.',409)
        body=dict(doc,source_artifact=self.repo.blob(raw),package_id=req['package_id'],reference_bundle_id=req['reference_bundle_id'],policy_id=req['policy_id'])
        key=self.repo.put('recorded_approval',body);return dict(body,record_id=key)

    def promote(self,request_id,owner_record_id,adviser_record_id):
        req=self.repo.get('approval_request',request_id);c=ScenarioWorkloadService(self.repo).candidate(req['candidate_id'])
        for key,role in [(owner_record_id,'DATA_OWNER'),(adviser_record_id,'ADVISER')]:
            r=self.repo.get('recorded_approval',key)
            if r['request_id']!=request_id or r['role']!=role or r['decision']!='APPROVED' or r['policy_id']!=c['policy_id']:
                raise StagingError('APPROVAL_BINDING','Signoff is not bound to this scope, policy and role.',409)
            self.repo.artifact(r['source_artifact'])
            for a in r['evidence_artifact_ids']:self.repo.artifact(a)
        ledger=frame(self.repo.artifact(c['ledger_artifact']).read_bytes())
        choices=[req['decisions'][r['Product_ID']+'|'+r['Region']] for r in ledger.to_dict('records')]
        ledger['Scope_Disposition']=[d['disposition'] for d in choices];ledger['Scope_Reason']=[d['reason'] for d in choices]
        if (ledger.Scope_Disposition.eq('HOLD') & ledger.Regional_Forecast_Qty.gt(1e-9)).any():
            raise StagingError('SCOPE_PENDING','Positive unresolved quantities require explicit justified disposition before a run.',409)
        ledger['Simulation_Eligible_Flag']=ledger.Scope_Disposition.eq('INCLUDE') & ledger.Regional_Forecast_Qty.gt(1e-9)
        if not ledger.Simulation_Eligible_Flag.any():raise StagingError('EMPTY_PHYSICAL_SCOPE','No admitted physical demand exists.',409)
        f=SavedForecastService(self.repo).data(c['package_id']);validate_ledger(f,ledger)
        # Per-product evidence determines flags; no stock/cost/UOM value is supplied here.
        products=json.loads(self.repo.artifact(c['products_artifact']).read_text());mapped={p['Product_ID']:p['physical_mapping_ready'] for p in products}
        ledger['Physical_Product_Flag']=ledger.Product_ID.map(mapped)
        ledger['Product_Simulation_Eligible_Flag']=ledger.Product_ID.map(mapped)
        ledger['Exclusion_Reason']=ledger.Scope_Reason.where(~ledger.Simulation_Eligible_Flag,'READY')
        refs={r:frame(self.repo.artifact(a).read_bytes()) for r,a in c['references'].items()}
        report=preflight(ledger,refs,approval_status='APPROVED')
        if not report['execution_ready']:raise StagingError('PREFLIGHT_BLOCKED','Source input contract remains blocked after signoff.',409,report)
        from analytics.simulation.runner import demand_workload_hash
        artifact=self.repo.blob(ledger.to_csv(index=False).encode())
        w={'schema_version':2,'status':'VALIDATED','candidate_id':req['candidate_id'],'package_id':c['package_id'],'policy_id':c['policy_id'],
           'policy_version':c['policy_version'],'reference_bundle_id':c['reference_bundle_id'],'references':c['references'],
           'scope_id':identity({'scope':c['scope_id'],'decisions':req['decisions']}),'scope_request_id':request_id,'scope_artifact':c['scope_artifact'],
           'demand_artifact':artifact,'ledger_artifact':artifact,'demand_workload_hash':demand_workload_hash(ledger),
           'source_quantity':float(f.Forecast_Qty.sum()),'admitted_quantity':float(ledger.loc[ledger.Simulation_Eligible_Flag,'Regional_Forecast_Qty'].sum()),
           'signoff_record_ids':[owner_record_id,adviser_record_id],'preflight':report}
        wid=self.repo.put('workload',w)
        aid=self.repo.put('approval',{'schema_version':2,'status':'APPROVED','workload_id':wid,'package_id':c['package_id'],'reference_bundle_id':c['reference_bundle_id'],
            'policy_id':c['policy_id'],'policy_version':c['policy_version'],'scope_request_id':request_id,'record_ids':[owner_record_id,adviser_record_id]})
        return {'workload_id':wid,'approval_id':aid,'status':'VALIDATED_NOT_AUTHORIZED_FOR_EXECUTION'}


def validate_governed_workload(repo,w,approval):
    """Recheck conservation, exact frozen masks and actual recorded source evidence."""
    import numpy as np
    c=ScenarioWorkloadService(repo).candidate(w['candidate_id'])
    req=repo.get('approval_request',w['scope_request_id'])
    if (req['candidate_id']!=w['candidate_id'] or req['package_id']!=w['package_id'] or req['policy_id']!=w['policy_id'] or
        w['policy_id']!=c['policy_id'] or w['references']!=c['references'] or approval.get('scope_request_id')!=w['scope_request_id'] or
        approval.get('record_ids')!=w['signoff_record_ids'] or w['policy_version']!=c['policy_version'] or
        w['scope_id']!=identity({'scope':c['scope_id'],'decisions':req['decisions']})):
        raise StagingError('APPROVAL_BINDING','Governed scope, policy and signoffs do not match.',409)
    roles=set()
    for key in w['signoff_record_ids']:
        r=repo.get('recorded_approval',key)
        if r['request_id']!=w['scope_request_id'] or r['decision']!='APPROVED' or r['policy_id']!=w['policy_id']:
            raise StagingError('APPROVAL_BINDING','Recorded signoff differs from approved scope.',409)
        source=json.loads(repo.artifact(r['source_artifact']).read_text())
        if any(r.get(k)!=v for k,v in source.items()):raise StagingError('SIGNOFF_SOURCE','Signoff no longer matches its source document.',409)
        for a in r['evidence_artifact_ids']:repo.artifact(a)
        roles.add(r['role'])
    if roles!={'DATA_OWNER','ADVISER'}:raise StagingError('APPROVAL_ROLE','Both source scope and model-assumption signoffs are necessary.',409)
    original=frame(repo.artifact(c['ledger_artifact']).read_bytes());ledger=frame(repo.artifact(w['ledger_artifact']).read_bytes())
    if w['demand_artifact']!=w['ledger_artifact']:raise StagingError('WORKLOAD_LINEAGE','Full accounted ledger is required as demand input.',409)
    f=SavedForecastService(repo).data(w['package_id']);validate_ledger(f,ledger)
    keys=['Product_ID','Forecast_Week','Region']
    left=ledger.set_index(keys).sort_index();right=original.set_index(keys).sort_index()
    if not left.index.equals(right.index):raise StagingError('SCOPE_COVERAGE','Workload omits or adds allocation buckets.',409)
    for col in ['Product_Forecast_Qty','Regional_Forecast_Qty','Historical_Region_Share']:
        if not np.isclose(left[col],right[col],atol=1e-12 if col=='Historical_Region_Share' else 1e-6,rtol=0).all():
            raise StagingError('QUANTITY_CHANGED','Governed workload changed source quantities or shares.',409)
    expected=[req['decisions'][r['Product_ID']+'|'+r['Region']]['disposition'] for r in ledger.to_dict('records')]
    if expected!=ledger.Scope_Disposition.tolist():raise StagingError('SCOPE_CHANGED','Applied scope differs from signed decisions.',409)
    from services.scenario_coverage import flag
    eligible=ledger.Scope_Disposition.eq('INCLUDE') & ledger.Regional_Forecast_Qty.gt(1e-9)
    if not eligible.equals(ledger.Simulation_Eligible_Flag.map(flag)) or not eligible.any():raise StagingError('ELIGIBILITY_CHANGED','Eligibility mask differs from approved scope.',409)
    from analytics.simulation.runner import demand_workload_hash
    if demand_workload_hash(ledger)!=w['demand_workload_hash']:raise StagingError('WORKLOAD_CHANGED','Normalized workload hash differs.',409)


def scoring_rule_for_workload(repo,w):
    key=w.get('scoring_rule_artifact')
    if not key:return None
    req=repo.get('rule_request',w['scoring_request_id']);record=repo.get('recorded_approval',w['scoring_approval_record_id'])
    if req['candidate_id']!=w['candidate_id'] or req['policy_id']!=w['policy_id'] or req['package_id']!=w['package_id'] or record['request_id']!=w['scoring_request_id'] or record['role']!='ADVISER' or record['decision']!='APPROVED':
        raise StagingError('RULE_BINDING','Scoring approval must bind this exact candidate and policy.',409)
    source=json.loads(repo.artifact(record['source_artifact']).read_text())
    if any(record.get(k)!=v for k,v in source.items()):raise StagingError('SIGNOFF_SOURCE','Rule signoff source mismatch.',409)
    for evidence in record['evidence_artifact_ids']:repo.artifact(evidence)
    rule=json.loads(repo.artifact(key).read_text())
    if identity(rule)!=req['rule_sha256'] or rule!=req['rule']:raise StagingError('RULE_CHANGED','Scoring rule differs from approved content.',409)
    if req.get('source_rule_artifact'):
        source_rule=json.loads(repo.artifact(req['source_rule_artifact']).read_text())
        if source_rule!=rule:raise StagingError('RULE_SOURCE','Recorded rule source differs.',409)
    from analytics.simulation.weighted_evaluation import validate_rule,_normalization
    rule=validate_rule(rule)
    if any(_normalization(item,rule)[1]!='READY' for item in rule['items']):raise StagingError('RULE_NOT_READY','Approved fixed scales required.',409)
    return rule


def attach_recorded_rule(repo,workload_id,approval_id,rule_request_id,adviser_record_id):
    """New immutable workload revision; new execution permit required afterwards."""
    from services.saved_simulation_service import SavedSimulationService
    w=dict(SavedSimulationService(repo).validated_workload(workload_id,approval_id))
    req=repo.get('rule_request',rule_request_id)
    w.update(scoring_request_id=rule_request_id,scoring_approval_record_id=adviser_record_id,
             scoring_rule_artifact=repo.blob(canonical(req['rule']).encode()),parent_workload_id=workload_id)
    scoring_rule_for_workload(repo,w)
    wid=repo.put('workload',w);approval=repo.get('approval',approval_id)
    approval=dict(approval,workload_id=wid,scoring_request_id=rule_request_id,scoring_approval_record_id=adviser_record_id)
    aid=repo.put('approval',approval)
    return {'workload_id':wid,'approval_id':aid,'status':'SCORING_RULE_ATTACHED_NOT_EXECUTION_AUTHORIZATION'}
