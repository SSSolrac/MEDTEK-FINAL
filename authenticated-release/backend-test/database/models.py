from sqlalchemy import Float
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    CheckConstraint,
    Date,
    DateTime,
    DECIMAL,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from database.database import Base


ID_TYPE = BigInteger().with_variant(Integer, "sqlite")


class Upload(Base):
    __tablename__ = "uploads"

    upload_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    dataset_type = Column(
        String(50),
        nullable=False,
    )

    original_filename = Column(
        String(255),
        nullable=False,
    )

    stored_filename = Column(
        String(255),
    )

    stored_path = Column(
        Text,
    )

    file_extension = Column(
        String(20),
    )

    file_size_bytes = Column(
        BigInteger,
    )

    row_count = Column(
        Integer,
    )

    status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    validation_message = Column(
        Text,
    )

    validation_summary = Column(
        Text,
    )

    uploaded_by = Column(
        String(100),
    )

    uploaded_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    validated_at = Column(
        DateTime,
    )

    processed_at = Column(
        DateTime,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    forecast_run_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    model_type = Column(
        String(50),
        nullable=False,
    )

    forecast_frequency = Column(
        String(20),
        nullable=False,
        default="WEEKLY",
    )

    training_start_date = Column(Date)
    training_end_date = Column(Date)

    forecast_start_date = Column(Date)
    forecast_end_date = Column(Date)

    status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    input_dataset_hash = Column(
        String(128),
    )

    started_at = Column(DateTime)
    completed_at = Column(DateTime)

    error_message = Column(Text)
    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )


class ForecastResult(Base):
    __tablename__ = "forecast_results"

    forecast_result_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        nullable=False,
    )

    product_id = Column(
        String(100),
        nullable=False,
    )

    location_code = Column(
        String(100),
        nullable=True,
    )

    forecast_period_start = Column(
        Date,
        nullable=False,
    )

    forecast_period_end = Column(Date)

    forecast_quantity = Column(
        Float(53, asdecimal=False),
        nullable=False,
    )

    lower_confidence_bound = Column(
        DECIMAL(18, 6),
    )

    upper_confidence_bound = Column(
        DECIMAL(18, 6),
    )

    status = Column(
        String(30),
        nullable=False,
        default="READY",
    )

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )


class ForecastMetric(Base):
    __tablename__ = "forecast_metrics"

    forecast_metric_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        nullable=False,
    )

    product_id = Column(
        String(100),
    )

    location_code = Column(
        String(100),
    )

    metric_name = Column(
        String(50),
        nullable=False,
    )

    metric_value = Column(
        Float(53, asdecimal=False),
    )

    unit = Column(
        String(30),
    )

    status = Column(
        String(30),
        nullable=False,
        default="READY",
    )

    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )


class ForecastProductModel(Base):
    __tablename__ = "forecast_product_models"

    forecast_product_model_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        nullable=False,
    )

    product_id = Column(
        String(100),
        nullable=False,
    )

    selected_model = Column(
        String(50),
    )

    selected_configuration = Column(
        String(255),
    )

    forecastability_flag = Column(
        String(50),
    )

    forecast_status = Column(
        String(30),
    )

    final_model_used = Column(
        String(50),
    )

    final_configuration_used = Column(
        String(255),
    )

    final_fit_status = Column(
        String(30),
    )

    fallback_reason = Column(Text)

    training_start_date = Column(Date)
    training_end_date = Column(Date)

    training_weeks = Column(Integer)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "forecast_run_id",
            "product_id",
            name="uq_forecast_product_model_run_product",
        ),
    )


class ForecastDemandAllocation(Base):
    __tablename__ = "forecast_demand_allocations"

    forecast_allocation_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        nullable=False,
    )

    product_id = Column(
        String(100),
        nullable=False,
    )

    region = Column(
        String(100),
        nullable=False,
    )

    forecast_week = Column(
        Date,
        nullable=False,
    )

    product_forecast_quantity = Column(
        Float(53, asdecimal=False),
        nullable=False,
    )

    historical_region_share = Column(
        Float(53, asdecimal=False),
    )

    regional_forecast_quantity = Column(
        Float(53, asdecimal=False),
        nullable=False,
    )

    selected_model = Column(
        String(50),
    )

    forecastability_flag = Column(
        String(50),
    )

    physical_product_flag = Column(Boolean)

    product_simulation_eligible_flag = Column(Boolean)

    simulation_eligible_flag = Column(Boolean)

    exclusion_reason = Column(Text)

    forecast_source = Column(
        String(255),
    )

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "forecast_run_id",
            "product_id",
            "region",
            "forecast_week",
            name="uq_forecast_allocation_run_product_region_week",
        ),
    )


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    simulation_run_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        nullable=False,
    )

    random_seed = Column(Integer)

    workload_hash = Column(
        String(128),
    )

    simulation_horizon_days = Column(
        DECIMAL(10, 2),
    )

    status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    started_at = Column(DateTime)
    completed_at = Column(DateTime)

    error_message = Column(Text)
    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )


class ScenarioResult(Base):
    __tablename__ = "scenario_results"

    scenario_result_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    simulation_run_id = Column(
        ID_TYPE,
        ForeignKey("simulation_runs.simulation_run_id"),
        nullable=False,
    )

    scenario_name = Column(
        String(30),
        nullable=False,
    )

    status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    logical_order_count = Column(Integer)

    requested_quantity = Column(
        Float(53, asdecimal=False),
    )

    immediate_fulfilled_quantity = Column(
        Float(53, asdecimal=False),
    )

    completed_delivery_count = Column(Integer)
    stockout_event_count = Column(Integer)

    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "simulation_run_id",
            "scenario_name",
            name="uq_simulation_scenario",
        ),
    )


class KPIResult(Base):
    __tablename__ = "kpi_results"

    kpi_result_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    scenario_result_id = Column(
        ID_TYPE,
        ForeignKey("scenario_results.scenario_result_id"),
        nullable=False,
    )

    kpi_code = Column(
        String(100),
        nullable=False,
    )

    kpi_name = Column(
        String(150),
        nullable=False,
    )

    value = Column(
        Float(53, asdecimal=False),
    )

    unit = Column(
        String(30),
    )

    status = Column(
        String(30),
        nullable=False,
        default="NOT_READY",
    )

    calculation_basis = Column(Text)
    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "scenario_result_id",
            "kpi_code",
            name="uq_scenario_kpi",
        ),
    )


class CostResult(Base):
    __tablename__ = "cost_results"

    cost_result_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    scenario_result_id = Column(
        ID_TYPE,
        ForeignKey("scenario_results.scenario_result_id"),
        nullable=False,
    )

    cost_code = Column(
        String(100),
        nullable=False,
    )

    cost_name = Column(
        String(150),
        nullable=False,
    )

    amount = Column(
        Float(53, asdecimal=False),
    )

    currency = Column(
        String(10),
        nullable=False,
        default="PHP",
    )

    status = Column(
        String(30),
        nullable=False,
        default="NOT_READY",
    )

    cost_basis = Column(
        String(100),
    )

    provisional_flag = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    blocker_message = Column(Text)
    notes = Column(Text)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "scenario_result_id",
            "cost_code",
            name="uq_scenario_cost",
        ),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"

    recommendation_id = Column(
        ID_TYPE,
        primary_key=True,
        autoincrement=True,
    )

    simulation_run_id = Column(
        ID_TYPE,
        ForeignKey("simulation_runs.simulation_run_id"),
        nullable=False,
    )

    status = Column(
        String(30),
        nullable=False,
        default="NOT_READY",
    )

    recommended_scenario = Column(
        String(30),
    )

    cost_winner = Column(
        String(30),
    )

    service_winner = Column(
        String(30),
    )

    recommendation_summary = Column(Text)
    rationale = Column(Text)

    cost_comparison_status = Column(
        String(30),
    )

    service_comparison_status = Column(
        String(30),
    )

    generated_at = Column(DateTime)

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )


class ForecastRunUpload(Base):
    __tablename__ = "forecast_run_uploads"

    forecast_run_id = Column(
        ID_TYPE,
        ForeignKey("forecast_runs.forecast_run_id"),
        primary_key=True,
    )

    upload_id = Column(
        ID_TYPE,
        ForeignKey("uploads.upload_id"),
        primary_key=True,
    )


class SimulationRunUpload(Base):
    __tablename__ = "simulation_run_uploads"

    simulation_run_id = Column(
        ID_TYPE,
        ForeignKey("simulation_runs.simulation_run_id"),
        primary_key=True,
    )

    upload_id = Column(
        ID_TYPE,
        ForeignKey("uploads.upload_id"),
        primary_key=True,
    )


class RunImport(Base):
    __tablename__ = "run_imports"

    run_import_id = Column(ID_TYPE, primary_key=True, autoincrement=True)
    import_kind = Column(String(20), nullable=False)
    identity_sha256 = Column(String(64), nullable=False)
    manifest_version = Column(Integer, nullable=False)
    interpretation_version = Column(String(50), nullable=False)
    manifest_json = Column(Text, nullable=False)
    forecast_run_id = Column(ID_TYPE, ForeignKey("forecast_runs.forecast_run_id"), unique=True)
    simulation_run_id = Column(ID_TYPE, ForeignKey("simulation_runs.simulation_run_id"), unique=True)
    imported_at = Column(DateTime, nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("import_kind", "identity_sha256", name="uq_run_import_identity"),
        CheckConstraint(
            "(import_kind = 'FORECAST' AND forecast_run_id IS NOT NULL AND simulation_run_id IS NULL) "
            "OR (import_kind = 'SIMULATION' AND simulation_run_id IS NOT NULL AND forecast_run_id IS NULL)",
            name="ck_run_import_owner",
        ),
        CheckConstraint("length(identity_sha256) = 64", name="ck_run_import_hash_length"),
    )


class ImportArtifact(Base):
    __tablename__ = "import_artifacts"

    import_artifact_id = Column(ID_TYPE, primary_key=True, autoincrement=True)
    run_import_id = Column(ID_TYPE, ForeignKey("run_imports.run_import_id"), nullable=False)
    artifact_role = Column(String(100), nullable=False)
    source_filename = Column(Text, nullable=False)
    sha256 = Column(String(64), nullable=False)
    byte_size = Column(BigInteger, nullable=False)
    archive_path = Column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint("run_import_id", "artifact_role", name="uq_import_artifact_role"),
        CheckConstraint("byte_size >= 0", name="ck_import_artifact_size"),
        CheckConstraint("length(sha256) = 64", name="ck_import_artifact_hash_length"),
    )


class WeightedEvaluation(Base):
    __tablename__ = 'weighted_evaluations'
    __table_args__ = (UniqueConstraint('simulation_run_id', 'scoring_rule_version', name='uq_weighted_run_rule'),)
    evaluation_id = Column(ID_TYPE, primary_key=True, autoincrement=True)
    simulation_run_id = Column(ID_TYPE, ForeignKey('simulation_runs.simulation_run_id'), nullable=False)
    scoring_rule_version = Column(String(100), nullable=False)
    scoring_rule_sha256 = Column(String(64), nullable=False)
    evaluation_status = Column(String(30), nullable=False)
    centralized_score = Column(DECIMAL(24, 10))
    decentralized_score = Column(DECIMAL(24, 10))
    score_difference = Column(DECIMAL(24, 10))
    rule_json = Column(Text, nullable=False)
    result_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class WeightedScenarioEvaluation(Base):
    __tablename__ = 'weighted_scenario_evaluations'
    __table_args__ = (UniqueConstraint('evaluation_id', 'scenario', name='uq_weighted_scenario'),)
    scenario_evaluation_id = Column(ID_TYPE, primary_key=True, autoincrement=True)
    evaluation_id = Column(ID_TYPE, ForeignKey('weighted_evaluations.evaluation_id'), nullable=False)
    scenario = Column(String(30), nullable=False)
    evaluation_status = Column(String(30), nullable=False)
    overall_score = Column(DECIMAL(24, 10))
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class WeightedKPIEvaluation(Base):
    __tablename__ = 'weighted_kpi_evaluations'
    __table_args__ = (UniqueConstraint('scenario_evaluation_id', 'kpi_code', name='uq_weighted_kpi'),)
    item_id = Column(ID_TYPE, primary_key=True, autoincrement=True)
    scenario_evaluation_id = Column(ID_TYPE, ForeignKey('weighted_scenario_evaluations.scenario_evaluation_id'), nullable=False)
    kpi_code = Column(String(100), nullable=False)
    raw_value = Column(DECIMAL(24, 10))
    raw_status = Column(String(40), nullable=False)
    weight = Column(DECIMAL(6, 3), nullable=False)
    direction = Column(String(30), nullable=False)
    normalization_status = Column(String(40), nullable=False)
    normalization_method = Column(String(100))
    normalization_parameters_json = Column(Text, nullable=False)
    normalized_score = Column(DECIMAL(24, 10))
    weighted_contribution = Column(DECIMAL(24, 10))
    benchmark_status = Column(String(30), nullable=False)
    benchmark_json = Column(Text, nullable=False)
    blocker = Column(Text)
    provenance_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
