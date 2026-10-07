-- ============================================================
-- MEDTEK DSS - INITIAL DATABASE SCHEMA
-- ============================================================


-- ============================================================
-- 1. UPLOADS
-- Tracks uploaded source datasets and validation status.
-- ============================================================

CREATE TABLE uploads (
    upload_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    dataset_type VARCHAR(50) NOT NULL,

    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255),
    stored_path TEXT,

    file_extension VARCHAR(20),
    file_size_bytes BIGINT,
    row_count INTEGER,

    status VARCHAR(30) NOT NULL DEFAULT 'PENDING',

    validation_message TEXT,
    validation_summary TEXT,

    uploaded_by VARCHAR(100),

    uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    validated_at TIMESTAMP,
    processed_at TIMESTAMP,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- 2. FORECAST RUNS
-- One execution of SARIMA or Exponential Smoothing.
-- ============================================================

CREATE TABLE forecast_runs (
    forecast_run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    model_type VARCHAR(50) NOT NULL,
    forecast_frequency VARCHAR(20) NOT NULL DEFAULT 'WEEKLY',

    training_start_date DATE,
    training_end_date DATE,

    forecast_start_date DATE,
    forecast_end_date DATE,

    status VARCHAR(30) NOT NULL DEFAULT 'PENDING',

    input_dataset_hash VARCHAR(128),

    started_at TIMESTAMP,
    completed_at TIMESTAMP,

    error_message TEXT,
    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- 3. FORECAST RESULTS
-- Product x time predictive forecast values. Location is optional because regional allocation occurs after forecasting.
-- ============================================================

CREATE TABLE forecast_results (
    forecast_result_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    forecast_run_id BIGINT NOT NULL,

    product_id VARCHAR(100) NOT NULL,
    location_code VARCHAR(100),

    forecast_period_start DATE NOT NULL,
    forecast_period_end DATE,

    forecast_quantity DECIMAL(18,6) NOT NULL,

    lower_confidence_bound DECIMAL(18,6),
    upper_confidence_bound DECIMAL(18,6),

    status VARCHAR(30) NOT NULL DEFAULT 'READY',

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_forecast_result_run
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id)
);


-- ============================================================
-- 4. FORECAST METRICS
-- MAE, RMSE, MAPE and Forecast Bias.
-- ============================================================

CREATE TABLE forecast_metrics (
    forecast_metric_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    forecast_run_id BIGINT NOT NULL,

    product_id VARCHAR(100),
    location_code VARCHAR(100),

    metric_name VARCHAR(50) NOT NULL,
    metric_value DECIMAL(18,6),

    unit VARCHAR(30),

    status VARCHAR(30) NOT NULL DEFAULT 'READY',

    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_forecast_metric_run
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id)
);


-- ============================================================
-- 5. FORECAST PRODUCT MODELS
-- One selected/final forecasting model per product.
-- ============================================================

CREATE TABLE forecast_product_models (
    forecast_product_model_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    forecast_run_id BIGINT NOT NULL,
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

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_forecast_product_model_run
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id),

    CONSTRAINT uq_forecast_product_model_run_product
        UNIQUE (
            forecast_run_id,
            product_id
        )
);


-- ============================================================
-- 6. FORECAST DEMAND ALLOCATIONS
-- Forecast-to-simulation interface.
-- Product-week forecasts are allocated to regions using
-- historical regional shares before simulation.
-- ============================================================

CREATE TABLE forecast_demand_allocations (
    forecast_allocation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    forecast_run_id BIGINT NOT NULL,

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

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_forecast_allocation_run
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id),

    CONSTRAINT uq_forecast_allocation_run_product_region_week
        UNIQUE (
            forecast_run_id,
            product_id,
            region,
            forecast_week
        )
);


CREATE INDEX ix_forecast_results_run_product_week
    ON forecast_results (
        forecast_run_id,
        product_id,
        forecast_period_start
    );

CREATE INDEX ix_forecast_metrics_run_product
    ON forecast_metrics (
        forecast_run_id,
        product_id
    );

CREATE INDEX ix_forecast_allocations_run_region_week
    ON forecast_demand_allocations (
        forecast_run_id,
        region,
        forecast_week
    );


-- ============================================================
-- 7. SIMULATION RUNS
-- One Centralized vs Decentralized simulation comparison.
-- ============================================================

CREATE TABLE simulation_runs (
    simulation_run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    forecast_run_id BIGINT NOT NULL,

    random_seed INTEGER,
    workload_hash VARCHAR(128),

    simulation_horizon_days DECIMAL(10,2),

    status VARCHAR(30) NOT NULL DEFAULT 'PENDING',

    started_at TIMESTAMP,
    completed_at TIMESTAMP,

    error_message TEXT,
    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_simulation_forecast
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id)
);


-- ============================================================
-- 6. SCENARIO RESULTS
-- Separate record for CENTRALIZED and DECENTRALIZED.
-- ============================================================

CREATE TABLE scenario_results (
    scenario_result_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    simulation_run_id BIGINT NOT NULL,

    scenario_name VARCHAR(30) NOT NULL,

    status VARCHAR(30) NOT NULL DEFAULT 'PENDING',

    logical_order_count INTEGER,

    requested_quantity DECIMAL(18,6),
    immediate_fulfilled_quantity DECIMAL(18,6),

    completed_delivery_count INTEGER,
    stockout_event_count INTEGER,

    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_scenario_simulation
        FOREIGN KEY (simulation_run_id)
        REFERENCES simulation_runs(simulation_run_id),

    CONSTRAINT uq_simulation_scenario
        UNIQUE (simulation_run_id, scenario_name)
);


-- ============================================================
-- 7. KPI RESULTS
-- Stores Lead Time, OTIF, Availability, OFR, Stockouts,
-- Resource Utilization, etc.
-- ============================================================

CREATE TABLE kpi_results (
    kpi_result_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    scenario_result_id BIGINT NOT NULL,

    kpi_code VARCHAR(100) NOT NULL,
    kpi_name VARCHAR(150) NOT NULL,

    value DECIMAL(20,6),

    unit VARCHAR(30),

    status VARCHAR(30) NOT NULL DEFAULT 'NOT_READY',

    calculation_basis TEXT,
    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_kpi_scenario
        FOREIGN KEY (scenario_result_id)
        REFERENCES scenario_results(scenario_result_id),

    CONSTRAINT uq_scenario_kpi
        UNIQUE (scenario_result_id, kpi_code)
);


-- ============================================================
-- 8. COST RESULTS
-- Stores TLC components and readiness/provisional status.
-- ============================================================

CREATE TABLE cost_results (
    cost_result_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    scenario_result_id BIGINT NOT NULL,

    cost_code VARCHAR(100) NOT NULL,
    cost_name VARCHAR(150) NOT NULL,

    amount DECIMAL(20,2),

    currency VARCHAR(10) NOT NULL DEFAULT 'PHP',

    status VARCHAR(30) NOT NULL DEFAULT 'NOT_READY',

    cost_basis VARCHAR(100),

    provisional_flag BOOLEAN NOT NULL DEFAULT FALSE,

    blocker_message TEXT,
    notes TEXT,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_cost_scenario
        FOREIGN KEY (scenario_result_id)
        REFERENCES scenario_results(scenario_result_id),

    CONSTRAINT uq_scenario_cost
        UNIQUE (scenario_result_id, cost_code)
);


-- ============================================================
-- 9. RECOMMENDATIONS
-- Stores the final or pending cost-service recommendation.
-- ============================================================

CREATE TABLE recommendations (
    recommendation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    simulation_run_id BIGINT NOT NULL,

    status VARCHAR(30) NOT NULL DEFAULT 'NOT_READY',

    recommended_scenario VARCHAR(30),

    cost_winner VARCHAR(30),
    service_winner VARCHAR(30),

    recommendation_summary TEXT,
    rationale TEXT,

    cost_comparison_status VARCHAR(30),
    service_comparison_status VARCHAR(30),

    generated_at TIMESTAMP,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_recommendation_simulation
        FOREIGN KEY (simulation_run_id)
        REFERENCES simulation_runs(simulation_run_id)
);


-- ============================================================
-- 10. FORECAST RUN -> UPLOAD TRACEABILITY
-- Tracks which uploaded datasets were used for each forecast.
-- ============================================================

CREATE TABLE forecast_run_uploads (
    forecast_run_id BIGINT NOT NULL,
    upload_id BIGINT NOT NULL,

    PRIMARY KEY (
        forecast_run_id,
        upload_id
    ),

    CONSTRAINT fk_forecast_upload_forecast
        FOREIGN KEY (forecast_run_id)
        REFERENCES forecast_runs(forecast_run_id),

    CONSTRAINT fk_forecast_upload_upload
        FOREIGN KEY (upload_id)
        REFERENCES uploads(upload_id)
);


-- ============================================================
-- 11. SIMULATION RUN -> UPLOAD TRACEABILITY
-- Tracks which uploaded datasets were used for each simulation.
-- ============================================================

CREATE TABLE simulation_run_uploads (
    simulation_run_id BIGINT NOT NULL,
    upload_id BIGINT NOT NULL,

    PRIMARY KEY (
        simulation_run_id,
        upload_id
    ),

    CONSTRAINT fk_simulation_upload_simulation
        FOREIGN KEY (simulation_run_id)
        REFERENCES simulation_runs(simulation_run_id),

    CONSTRAINT fk_simulation_upload_upload
        FOREIGN KEY (upload_id)
        REFERENCES uploads(upload_id)
);

-- Append-only import registry: SQLite-compatible additive DDL.
-- No backfill or alteration of existing run tables.
CREATE TABLE run_imports (
	run_import_id INTEGER NOT NULL,
	import_kind VARCHAR(20) NOT NULL,
	identity_sha256 VARCHAR(64) NOT NULL,
	manifest_version INTEGER NOT NULL,
	interpretation_version VARCHAR(50) NOT NULL,
	manifest_json TEXT NOT NULL,
	forecast_run_id INTEGER,
	simulation_run_id INTEGER,
	imported_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (run_import_id),
	CONSTRAINT uq_run_import_identity UNIQUE (import_kind, identity_sha256),
	CONSTRAINT ck_run_import_owner CHECK ((import_kind = 'FORECAST' AND forecast_run_id IS NOT NULL AND simulation_run_id IS NULL) OR (import_kind = 'SIMULATION' AND simulation_run_id IS NOT NULL AND forecast_run_id IS NULL)),
	CONSTRAINT ck_run_import_hash_length CHECK (length(identity_sha256) = 64),
	UNIQUE (forecast_run_id),
	FOREIGN KEY(forecast_run_id) REFERENCES forecast_runs (forecast_run_id),
	UNIQUE (simulation_run_id),
	FOREIGN KEY(simulation_run_id) REFERENCES simulation_runs (simulation_run_id)
);

CREATE TABLE import_artifacts (
	import_artifact_id INTEGER NOT NULL,
	run_import_id INTEGER NOT NULL,
	artifact_role VARCHAR(100) NOT NULL,
	source_filename TEXT NOT NULL,
	sha256 VARCHAR(64) NOT NULL,
	byte_size BIGINT NOT NULL,
	archive_path TEXT NOT NULL,
	PRIMARY KEY (import_artifact_id),
	CONSTRAINT uq_import_artifact_role UNIQUE (run_import_id, artifact_role),
	CONSTRAINT ck_import_artifact_size CHECK (byte_size >= 0),
	CONSTRAINT ck_import_artifact_hash_length CHECK (length(sha256) = 64),
	FOREIGN KEY(run_import_id) REFERENCES run_imports (run_import_id)
);


-- Additive manuscript weighted evaluation persistence.

CREATE TABLE weighted_evaluations (
	evaluation_id INTEGER NOT NULL,
	simulation_run_id INTEGER NOT NULL,
	scoring_rule_version VARCHAR(100) NOT NULL,
	scoring_rule_sha256 VARCHAR(64) NOT NULL,
	evaluation_status VARCHAR(30) NOT NULL,
	centralized_score DECIMAL(24, 10),
	decentralized_score DECIMAL(24, 10),
	score_difference DECIMAL(24, 10),
	rule_json TEXT NOT NULL,
	result_json TEXT NOT NULL,
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (evaluation_id),
	CONSTRAINT uq_weighted_run_rule UNIQUE (simulation_run_id, scoring_rule_version),
	FOREIGN KEY(simulation_run_id) REFERENCES simulation_runs (simulation_run_id)
);

CREATE TABLE weighted_scenario_evaluations (
	scenario_evaluation_id INTEGER NOT NULL,
	evaluation_id INTEGER NOT NULL,
	scenario VARCHAR(30) NOT NULL,
	evaluation_status VARCHAR(30) NOT NULL,
	overall_score DECIMAL(24, 10),
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (scenario_evaluation_id),
	CONSTRAINT uq_weighted_scenario UNIQUE (evaluation_id, scenario),
	FOREIGN KEY(evaluation_id) REFERENCES weighted_evaluations (evaluation_id)
);

CREATE TABLE weighted_kpi_evaluations (
	item_id INTEGER NOT NULL,
	scenario_evaluation_id INTEGER NOT NULL,
	kpi_code VARCHAR(100) NOT NULL,
	raw_value DECIMAL(24, 10),
	raw_status VARCHAR(40) NOT NULL,
	weight DECIMAL(6, 3) NOT NULL,
	direction VARCHAR(30) NOT NULL,
	normalization_status VARCHAR(40) NOT NULL,
	normalization_method VARCHAR(100),
	normalization_parameters_json TEXT NOT NULL,
	normalized_score DECIMAL(24, 10),
	weighted_contribution DECIMAL(24, 10),
	benchmark_status VARCHAR(30) NOT NULL,
	benchmark_json TEXT NOT NULL,
	blocker TEXT,
	provenance_json TEXT NOT NULL,
	created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
	PRIMARY KEY (item_id),
	CONSTRAINT uq_weighted_kpi UNIQUE (scenario_evaluation_id, kpi_code),
	FOREIGN KEY(scenario_evaluation_id) REFERENCES weighted_scenario_evaluations (scenario_evaluation_id)
);
