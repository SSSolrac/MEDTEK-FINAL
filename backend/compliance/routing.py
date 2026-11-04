"""Audit declared versus implemented topology without adding routes or running SimPy."""
from collections import defaultdict
from math import isfinite,isclose
from analytics.simulation.engine import ACTIVE_LOGISTICS_HUBS,MedTekSimulation,SimulationInputError

def topology_status():
 return {'required_centralized':['SUPPLIER','MANILA','CUSTOMER'],'implemented_centralized':['SUPPLIER','MANILA','CUSTOMER'],
 'required_decentralized':'SUPPLIER_TO_REGIONAL_HUBS_THEN_CUSTOMERS','implemented_decentralized':'SUPPLIER_TO_REGIONAL_HUBS_THEN_CUSTOMERS','legacy_decentralized':'SUPPLIER_TO_MANILA_TO_SATELLITES_THEN_CUSTOMERS',
 'active_hubs':sorted(ACTIVE_LOGISTICS_HUBS),'CDO_meaning':'CAGAYAN_DE_ORO; distinct from nonmoving CAGAYAN',
 'status':'IMPLEMENTED_INPUTS_BLOCKED','legacy_configuration_status':'BLOCKED_ARCHITECTURE_MISMATCH','fallback_method':'resolve_region_allocations','direct_supplier_routes_available':False,'direct_engine_software_status':'IMPLEMENTED','direct_engine_module':'compliance.direct_engine.DirectHubSimulation','default_legacy_configuration_activated_for_direct_model':False}

def validate_routes(edges,*,required_destinations=()):
 graph=defaultdict(list);issues=[];seen=set()
 for edge in edges:
  src,dst=edge['origin'],edge['destination'];pair=(src,dst)
  if pair in seen:issues.append('DUPLICATE_EDGE:'+str(pair))
  seen.add(pair)
  if src==dst:issues.append('SELF_LOOP:'+src)
  if src not in {'SUPPLIER',*ACTIVE_LOGISTICS_HUBS} or dst not in {'CUSTOMER',*ACTIVE_LOGISTICS_HUBS}:issues.append('UNKNOWN_LOCATION:'+str(pair))
  if edge.get('evidence_status')!='APPROVED' or not edge.get('source_hash'):issues.append('ROUTE_UNAPPROVED:'+str(pair))
  if src in ACTIVE_LOGISTICS_HUBS and dst in ACTIVE_LOGISTICS_HUBS and src!='MANILA':issues.append('UNSUPPORTED_TRANSFER:'+str(pair))
  graph[src].append(dst)
 visiting=set();done=set()
 def visit(node):
  if node in visiting:issues.append('ROUTING_CYCLE:'+node);return
  if node in done:return
  visiting.add(node)
  for child in graph[node]:visit(child)
  visiting.remove(node);done.add(node)
 visit('SUPPLIER');reachable=set(done)
 for node in list(graph):
  if node not in done:visit(node)
 for dst in required_destinations:
  if dst not in reachable:issues.append('UNREACHABLE:'+dst)
 return {'status':'VALID' if not issues else 'BLOCKED','issues':sorted(set(issues))}

def resolve_fixture(scenario,allocations,inventory,region,product):
 # Uses the real pure resolver with a minimal object; never constructs/runs engine environment.
 engine=object.__new__(MedTekSimulation);engine.scenario=scenario;engine.region_allocations=allocations;engine.inventory=inventory
 return engine.resolve_region_allocations(region,product)
