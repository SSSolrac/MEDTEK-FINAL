from typing import Any,Literal,Annotated
from pydantic import BaseModel,ConfigDict,Field,StrictInt,StringConstraints

EvidenceID=Annotated[str,StringConstraints(pattern=r'^[a-f0-9]{64}$')]
class Request(BaseModel):model_config=ConfigDict(extra='forbid')
class AssessmentRequest(Request):pass
class JobRequest(Request):
    workload_id:EvidenceID
    approval_id:EvidenceID
    permit_id:EvidenceID|None=None
    network_spec_id:EvidenceID|None=None
    network_signoff_ids:list[EvidenceID]|None=None
    seed:StrictInt=Field(default=42,ge=0,le=2**32-1)
    idempotency_key:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
class ComparisonRequest(Request):
    left_package_id:EvidenceID
    right_package_id:EvidenceID
    left_result_id:EvidenceID|None=None
    right_result_id:EvidenceID|None=None
class Document(BaseModel):
    model_config=ConfigDict(extra='allow',allow_inf_nan=False)
class PackageResponse(Document):
    package_id:str
    forecast_scenario_id:str
    official:Literal[False]=False
    official_selection_status:Literal['PENDING']='PENDING'
    statistics:dict[str,Any]
class ForecastResponse(Document):
    package_id:str
    count:int
    quantity:float
    records:list[dict[str,Any]]
class CoverageResponse(Document):
    package_id:str
    coverage_status:str
    admitted_quantity:float|None
    admitted_products:int|None
    records:list[dict[str,Any]]
class JobResponse(Document):
    id:str
    status:Literal['QUEUED','RUNNING','COMPLETED','FAILED','INTERRUPTED']
    result_id:str|None
class ResultResponse(Document):
    package_id:str
    result_id:str
    workload_id:str
    networks:list[dict[str,Any]]
class RecommendationResponse(Document):
    package_id:str
    result_id:str
    recommended_network:Literal['CENTRALIZED','DECENTRALIZED']|None
    evaluation_status:str
    summary:str

class PolicyRequest(Request):
    mode:Literal['FIXED_EXISTING']='FIXED_EXISTING'
    revision:StrictInt=Field(default=1,ge=1)
    parent_policy_id:EvidenceID|None=None
class CandidateRequest(Request):
    policy_id:EvidenceID
    assessment_id:EvidenceID|None=None
class ScopeDecision(Request):
    disposition:Literal['INCLUDE','EXCLUDE','HOLD']
    reason:str=Field(min_length=1)
class ScopeRequest(Request):
    candidate_id:EvidenceID
    decisions:dict[str,ScopeDecision]|None=None
class RuleRequest(Request):
    candidate_id:EvidenceID
class FourCaseRequest(Request):
    left_candidate_id:EvidenceID
    right_candidate_id:EvidenceID
    left_workload_id:EvidenceID|None=None
    right_workload_id:EvidenceID|None=None
    left_approval_id:EvidenceID|None=None
    right_approval_id:EvidenceID|None=None
    left_permit_id:EvidenceID|None=None
    right_permit_id:EvidenceID|None=None
    left_result_id:EvidenceID|None=None
    right_result_id:EvidenceID|None=None
    seed:StrictInt=Field(default=42,ge=0,le=2**32-1)
