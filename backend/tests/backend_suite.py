"""Run every declared unittest case across backend and simulation tests.

Historical test_*.py research/print scripts are not unittest suites: importing
those triggers full workbook loads/model searches and reports zero tests. Keep
those scripts intact, inventory them explicitly, and run declared cases without
import-time analytical side effects. Two lightweight assertion scripts are also
executed as FunctionTestCases; no declared TestCase is skipped.
"""
import ast
from pathlib import Path
import runpy
import unittest

BACKEND = Path(__file__).resolve().parents[1]
ASSERTION_SCRIPTS = {'test_model_selection.py', 'test_sarima_convergence_handling.py'}


def build_suite():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    diagnostics = []
    for folder, prefix in [(BACKEND / 'tests', 'tests'),
                           (BACKEND / 'analytics/simulation/tests', 'analytics.simulation.tests')]:
        for path in sorted(folder.glob('test_*.py')):
            tree = ast.parse(path.read_text())
            cases = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)
                     and any((isinstance(base, ast.Attribute) and base.attr == 'TestCase')
                             or (isinstance(base, ast.Name) and base.id == 'TestCase') for base in node.bases)]
            if cases:
                suite.addTests(loader.loadTestsFromName(prefix + '.' + path.stem))
            elif path.name in ASSERTION_SCRIPTS:
                suite.addTest(unittest.FunctionTestCase(lambda p=path: runpy.run_path(str(p)),
                    description=path.name + ' retained script assertions'))
            else:
                diagnostics.append(str(path.relative_to(BACKEND)))
    return suite, diagnostics


if __name__ == '__main__':
    suite, diagnostics = build_suite()
    print('All declared unittest cases included; no TestCase exclusions.')
    print('Standalone diagnostic/research scripts (not claimed as passing unittest tests):')
    print('\n'.join(diagnostics))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
