"""Add weighted evaluation tables on explicitly supplied NON-production copies."""
import argparse

from database.import_manifest import checked_database_path
from database.migrate_import_registry import existing_table_digests, migration_transaction
from database.models import WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation


def migrate_weighted_evaluation(database_path):
    checked_database_path(database_path)  # No production bypass for this migration.
    with migration_transaction(database_path) as connection:
        before = existing_table_digests(connection)
        for model in [WeightedEvaluation, WeightedScenarioEvaluation, WeightedKPIEvaluation]:
            model.__table__.create(connection, checkfirst=True)
        if existing_table_digests(connection, before) != before:
            raise RuntimeError('Existing rows changed during additive migration; rollback.')
        if connection.exec_driver_sql('PRAGMA integrity_check').all() != [('ok',)] or connection.exec_driver_sql('PRAGMA foreign_key_check').all():
            raise RuntimeError('Evaluation schema integrity check failed; rollback.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True)
    migrate_weighted_evaluation(parser.parse_args().database)
