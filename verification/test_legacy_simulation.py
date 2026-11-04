"""Run all 94 existing simulation cases with read-only old reference files isolated.
The two historical-output checks require saved old reports absent from the
accepted app copy. Redirect their test reference paths, never runner output.
"""
from pathlib import Path
import unittest,sys,json,shutil,hashlib
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'backend'))
D=Path.home()/'Downloads';ref=R/'evidence/legacy-reference-backend';out=ref/'data/outputs/simulation_runs';out.mkdir(parents=True,exist_ok=True);records=[]
for name in ['SIM_COST_COMPARISON.csv','SIM_KPI_COMPARISON.csv']:
 source=D/'Medtek_DSS/backend/data/outputs/simulation_runs'/name;target=out/name;shutil.copyfile(source,target);records.append(dict(source_path=str(source),copied_path=str(target),sha256=hashlib.sha256(source.read_bytes()).hexdigest(),role='OLD_736_WORKLOAD_REFERENCE_ONLY'))
(R/'evidence/LEGACY_TEST_REFERENCE_INPUTS.json').write_text(json.dumps(records,indent=2))
suite=unittest.defaultTestLoader.discover(str(R/'backend/analytics/simulation/tests'),top_level_dir=str(R/'backend'))
import analytics.simulation.tests.test_recommendation as rec
import analytics.simulation.tests.test_weighted_evaluation as weighted
rec.BACKEND=ref;weighted.__file__=str(ref/'analytics/simulation/tests/test_weighted_evaluation.py')
result=unittest.TextTestRunner(verbosity=2).run(suite);sys.exit(not result.wasSuccessful())
