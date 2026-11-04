"""Append-only eight-decision review register. No approval or activation HTTP backdoor."""
from datetime import datetime,timezone
from governed.handoff import DECISIONS
from governed.adapter import identity
from services.staging_settings import StagingError
TRANSITIONS={'DRAFT':{'SUBMITTED','SUPERSEDED'},'SUBMITTED':{'REVISION_REQUIRED','REJECTED','SUPERSEDED'},'REVISION_REQUIRED':{'SUBMITTED','SUPERSEDED'},'APPROVED':{'SUPERSEDED'},'REJECTED':{'SUPERSEDED'},'SUPERSEDED':set()}

def template(profile_hash):
 if not isinstance(profile_hash,str) or len(profile_hash)!=64 or any(c not in '0123456789abcdef' for c in profile_hash):raise ValueError('INVALID_PROFILE_HASH')
 return [dict(category=k,requested_configuration=profile_hash,profile_hash=profile_hash,evidence_reference=[],status='DRAFT',approving_authority=list(v),approved_by=None,decision_at=None,notes='',authorized_scope=None,version=1,conditions=[],expires_at=None) for k,v in DECISIONS.items()]

def submit(repo,body):
 if set(body)!={'previous_id','record'}:raise ValueError('REVIEW_SCHEMA')
 r=body['record'];baseline=template(r.get('profile_hash'))
 if set(r)!=set(baseline[0]) or r['category'] not in DECISIONS or r['approving_authority']!=list(DECISIONS[r['category']]):raise ValueError('DECISION_SCHEMA')
 if r['status']=='APPROVED' or r['approved_by'] is not None:raise StagingError('EXTERNAL_APPROVAL_REQUIRED','This review API cannot create approvals. Independently authenticated external evidence must be imported through the existing governed approval/permit lifecycle.',403)
 if r['status'] not in TRANSITIONS or type(r['version']) is not int or r['version']<1:raise ValueError('DECISION_STATE')
 if body['previous_id'] is None:
  if r['status']!='DRAFT' or r['version']!=1:raise ValueError('FIRST_REVISION_MUST_BE_DRAFT')
 else:
  previous=repo.get('research_decision',body['previous_id'])['record']
  if r['category']!=previous['category'] or r['profile_hash']!=previous['profile_hash'] or r['version']!=previous['version']+1 or r['status'] not in TRANSITIONS[previous['status']]:raise ValueError('INVALID_TRANSITION')
  # Multiple branches do not supersede one another silently; refuse stale review heads.
  if any(x['previous_id']==body['previous_id'] for x in repo.list('research_decision')):raise ValueError('STALE_REVIEW_VERSION')
 for k in ['decision_at','expires_at']:
  if r[k] is not None:
   d=datetime.fromisoformat(r[k])
   if d.tzinfo is None:raise ValueError('TIMEZONE_REQUIRED')
 for key in r['evidence_reference']:repo.artifact(key)
 key=repo.put('research_decision',body);return dict(body,record_id=key,execution_allowed=False)

def prepare_permit(plan,assumption_profile_id,cost_boundary_hash,decisions):
 from research.kpis import VERSION
 from governed.service import fingerprint,environment
 from governed.adapter import identity
 return dict(schema='RESEARCH_PERMIT_PROPOSAL_V1',forecast_sha256=plan['forecast_sha256'],forecast_package_id=plan['forecast_package_id'],workload_hash=plan['engine_demand_sha256'],scope=plan['scope'],network_configuration_versions=plan['configuration_ids'],assumption_profile_version=assumption_profile_id,cost_boundary=cost_boundary_hash,kpi_contract_version=VERSION,approval_records=decisions,execution_identity=dict(seed=plan['seed'],code_sha256=fingerprint(),environment_sha256=identity(environment())),execution_class='CAPSTONE_EXPERIMENT',authorization='DENIED',execution_allowed=False)

def verify_proposal(proposal,expected):
 if identity(proposal)!=identity(expected):raise ValueError('PERMIT_BINDING_MISMATCH')
 if proposal.get('authorization')!='DENIED' or proposal.get('execution_allowed') is not False:raise ValueError('NO_SELF_AUTHORIZATION')
 return dict(status='BINDINGS_MATCH_AUTHORIZATION_STILL_REQUIRED',proposal_hash=identity(proposal),execution_allowed=False)

def mirror_existing_approvals(repo,binding,*,attest_external_authorization=False):
 """Offline read-through of already validated source approvals; creates no approval authority."""
 if attest_external_authorization is not True:raise StagingError('EXTERNAL_APPROVAL_REQUIRED','An operator must attest existing external authorization; no decision can be self-signed here.',403)
 from governed.handoff import validate_binding,current_plan,_source_json
 validate_binding(repo,binding) # Existing D22/network/source/code/environment/eight-role validation.
 plan=current_plan(repo,binding['plan_id']);capsule=_source_json(repo,binding['binding_artifact_id']);out=[]
 for r in template(identity(plan['profile_ids'])):
  artifact=capsule['decision_artifact_ids'][r['category']];doc=_source_json(repo,artifact)
  r.update(status='APPROVED',approved_by=doc['approvers'],evidence_reference=[artifact]+doc['evidence_artifact_ids'],decision_at=doc['approved_at'],authorized_scope=plan['scope'],notes='Read-through of existing governed approval; not a new approval.',conditions=['Exact existing plan/profile and permit bindings only'])
  body=dict(previous_id=None,record=r,validated_existing_binding=binding);key=repo.put('research_decision_mirror',body);out.append(dict(body,record_id=key))
 return out
