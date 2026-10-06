from pathlib import Path
import sqlite3


DB_PATH = Path("data/medtek_dss.db")


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)

    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN")

        # --------------------------------------------------
        # Rebuild forecast_results so location_code can be
        # NULL for the true product-week forecast.
        # --------------------------------------------------
        conn.execute(
            """
            CREATE TABLE forecast_results_new (
                forecast_result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                forecast_run_id INTEGER NOT NULL,

                product_id VARCHAR(100) NOT NULL,
                location_code VARCHAR(100),

                forecast_period_start DATE NOT NULL,
                forecast_period_end DATE,

                forecast_quantity DECIMAL(18,6) NOT NULL,

                lower_confidence_bound DECIMAL(18,6),
                upper_confidence_bound DECIMAL(18,6),

                status VARCHAR(30) NOT NULL DEFAULT 'READY',

                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (forecast_run_id)
                    REFERENCES forecast_runs(forecast_run_id)
            )
            """
        )

        conn.execute(
            """
            INSERT INTO forecast_results_new (
                forecast_result_id,
                forecast_run_id,
                product_id,
                location_code,
                forecast_period_start,
                forecast_period_end,
                forecast_quantity,
                lower_confidence_bound,
                upper_confidence_bound,
                status,
                created_at
            )
            SELECT
                forecast_result_id,
                forecast_run_id,
                product_id,
                location_code,
                forecast_period_start,
                forecast_period_end,
                forecast_quantity,
                lower_confidence_bound,
                upper_confidence_bound,
                status,
                created_at
            FROM forecast_results
            """
        )

        conn.execute(
            "DROP TABLE forecast_results"
        )

        conn.execute(
            """
            ALTER TABLE forecast_results_new
            RENAME TO forecast_results
            """
        )

        # --------------------------------------------------
        # One row per Product_ID for the selected/final model.
        # --------------------------------------------------
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS forecast_product_models (
                forecast_product_model_id INTEGER PRIMARY KEY AUTOINCREMENT,

                forecast_run_id INTEGER NOT NULL,
                product_id VARCHAR(100) NOT NULL,

                selected_model VARCHAR(50),
                selected_configuration VARCHAR(255),

                forecastability_flag VARCHAR(50),
                forecast_status VARCHAR(30),

                final_model_used VARCHAR(50),
                final_configuration_used VARCHAR(255),
                final_fit_status VARCHAR(30),

                fallback_reason TEXT,

                training_start_date DATE,
                training_end_date DATE,
                training_weeks INTEGER,

                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (forecast_run_id)
                    REFERENCES forecast_runs(forecast_run_id),

                UNIQUE (
                    forecast_run_id,
                    product_id
                )
            )
            """
        )

        # --------------------------------------------------
        # Forecast -> simulation interface.
        #
        # This is NOT another predictive forecast.
        # It stores the regional allocation of product-week
        # forecasts used to build simulation demand.
        # --------------------------------------------------
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS forecast_demand_allocations (
                forecast_allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,

                forecast_run_id INTEGER NOT NULL,

                product_id VARCHAR(100) NOT NULL,
                region VARCHAR(100) NOT NULL,
                forecast_week DATE NOT NULL,

                product_forecast_quantity DECIMAL(18,6) NOT NULL,
                historical_region_share DECIMAL(18,10),
                regional_forecast_quantity DECIMAL(18,6) NOT NULL,

                selected_model VARCHAR(50),
                forecastability_flag VARCHAR(50),

                physical_product_flag BOOLEAN,
                product_simulation_eligible_flag BOOLEAN,
                simulation_eligible_flag BOOLEAN,

                exclusion_reason TEXT,
                forecast_source VARCHAR(255),

                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (forecast_run_id)
                    REFERENCES forecast_runs(forecast_run_id),

                UNIQUE (
                    forecast_run_id,
                    product_id,
                    region,
                    forecast_week
                )
            )
            """
        )

        # Useful query indexes.
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS
            ix_forecast_results_run_product_week
            ON forecast_results (
                forecast_run_id,
                product_id,
                forecast_period_start
            )
            """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS
            ix_forecast_metrics_run_product
            ON forecast_metrics (
                forecast_run_id,
                product_id
            )
            """
        )

        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS
            ix_forecast_allocations_run_region_week
            ON forecast_demand_allocations (
                forecast_run_id,
                region,
                forecast_week
            )
            """
        )

        conn.commit()

        conn.execute("PRAGMA foreign_keys = ON")

        print("Forecast schema migration: PASS")

        for table in [
            "forecast_runs",
            "forecast_results",
            "forecast_metrics",
            "forecast_product_models",
            "forecast_demand_allocations",
            "simulation_runs",
        ]:
            count = conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print(
                f"{table}: {count}"
            )

        linkage = conn.execute(
            """
            SELECT
                simulation_run_id,
                forecast_run_id
            FROM simulation_runs
            ORDER BY simulation_run_id
            """
        ).fetchall()

        print(
            "Simulation -> forecast linkage:",
            linkage,
        )

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()