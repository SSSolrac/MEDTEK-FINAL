import unittest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool
from database.weighted_evaluations import read_evaluation


class EvaluationConnectionScopeTests(unittest.TestCase):
    def test_catalog_inspection_reuses_single_session_connection(self):
        engine = create_engine('sqlite://', poolclass=QueuePool,
                               pool_size=1, max_overflow=0, pool_timeout=0.1)
        try:
            with Session(engine) as session:
                session.connection()  # Mirror the read-only API preflight.
                with patch('database.weighted_evaluations.evidence_frames', return_value=([], [])), \
                     patch('database.weighted_evaluations.build_weighted_evaluation', return_value={'evaluation_status':'NOT_READY'}):
                    result = read_evaluation(session, 1)
                self.assertEqual(result['evidence_origin'], 'READ_ONLY_LEGACY_RECONSTRUCTION')
                self.assertEqual(engine.pool.checkedout(), 1)
        finally:
            engine.dispose()

if __name__ == '__main__':
    unittest.main()
