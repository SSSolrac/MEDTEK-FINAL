from sqlalchemy import inspect

from database.database import Base, engine
from database import models


def init_database():
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    tables = inspector.get_table_names()

    print("=" * 60)
    print("MEDTEK DSS DATABASE INITIALIZATION")
    print("=" * 60)

    print(f"Database URL: {engine.url}")
    print(f"Tables created: {len(tables)}")
    print()

    for table in tables:
        print(f"- {table}")

    print()
    print("=" * 60)

    expected_tables = {
        "uploads",
        "forecast_runs",
        "forecast_results",
        "forecast_metrics",
        "forecast_product_models",
        "forecast_demand_allocations",
        "simulation_runs",
        "scenario_results",
        "kpi_results",
        "cost_results",
        "recommendations",
        "forecast_run_uploads",
        "simulation_run_uploads",
        "run_imports",
        "import_artifacts",
    }

    missing = expected_tables - set(tables)

    if missing:
        print("STATUS: FAILED")
        print("Missing tables:")

        for table in sorted(missing):
            print(f"- {table}")

    else:
        print("STATUS: PASS")
        print(f"All {len(expected_tables)} expected MedTek DSS tables exist.")

    print("=" * 60)


if __name__ == "__main__":
    init_database()
