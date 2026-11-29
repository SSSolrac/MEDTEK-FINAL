"""One forecast evidence statement reused by APIs, workload metadata and exports."""
from governed.service import PACKAGE
from governed.adapter import sha,read
HASHES={'A':'985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9','B':'dd4ee7b42bd3daff7eeb27ee092bd03e35eedf6f5703f5d96db8f1dbf87f066d'}
def status(scenario):
 if scenario not in HASHES:raise ValueError('UNKNOWN_FORECAST_SCENARIO')
 p=PACKAGE/('inputs/SCENARIO_'+scenario+'_FORECAST.csv')
 if not p.is_file():
  return dict(schema='FORECAST_EVIDENCE_V1',scenario=scenario,artifact_sha256=HASHES[scenario],
              status='PRIVATE_EVIDENCE_ARTIFACT_UNAVAILABLE',
              saved_model_forecast='REGISTERED_OUTPUT_HASH_EXPECTED_NOT_INDEPENDENTLY_RECHECKED',
              internal_retrospective_diagnostics='UNAVAILABLE',
              historical_holdout='NOT_VERIFIED_INVALID_EVALUATION',holdout_accuracy=None,
              prospective_validation='REQUIRES_TIMESTAMPED_PRE_CUTOFF_SNAPSHOT_AND_LATER_FINAL_ACTUALS',
              realized_2026_accuracy=None,observed_actuals='NOT_ESTABLISHED_FOR_2026',
              simulation_use='CONDITIONAL_MODELED_WORKLOAD_ONLY',official_selection=None)
 if sha(p)!=HASHES[scenario]:raise ValueError('FORECAST_CHANGED')
 return dict(schema='FORECAST_EVIDENCE_V1',scenario=scenario,artifact_sha256=HASHES[scenario],saved_model_forecast='IMMUTABLE_MODEL_OUTPUT',internal_retrospective_diagnostics='SEPARATE_FROM_INDEPENDENT_HOLDOUT',historical_holdout='NOT_VERIFIED_INVALID_EVALUATION',holdout_accuracy=None,prospective_validation='REQUIRES_TIMESTAMPED_PRE_CUTOFF_SNAPSHOT_AND_LATER_FINAL_ACTUALS',realized_2026_accuracy=None,observed_actuals='NOT_ESTABLISHED_FOR_2026',simulation_use='CONDITIONAL_MODELED_WORKLOAD_ONLY',official_selection=None)
