from decimal import Decimal

import pytest

from analytics.simulation.replication_summary import summarize_replications


def row(i):
    return {"run_id": f"run-{i}", "workload_hash": "workload", "metric": "cost",
            "central_seed": 2 * i, "decentral_seed": 2 * i + 1,
            "central_value": str(10 + i), "decentral_value": str(8 + i)}


def test_summary_uses_sample_variability_and_paired_differences():
    result = summarize_replications([row(1), row(2), row(3)])
    assert result["count"] == 3
    assert Decimal(result["centralized"]["mean"]) == 12
    assert Decimal(result["centralized"]["sample_sd"]) == 1
    assert Decimal(result["paired_central_minus_decentral"]["mean"]) == 2
    assert Decimal(result["paired_central_minus_decentral"]["sample_sd"]) == 0
    assert result["distribution_assumption"] is None


@pytest.mark.parametrize("change", [
    {"run_id": "run-1"}, {"central_seed": 2}, {"decentral_seed": 2},
    {"workload_hash": "other"}, {"metric": "other"}, {"central_value": "NaN"},
    {"decentral_value": "bad"}, {"central_seed": True},
])
def test_rejects_inconsistent_or_reused_results(change):
    with pytest.raises(ValueError):
        summarize_replications([row(1), {**row(2), **change}])


def test_requires_multiple_runs():
    with pytest.raises(ValueError):
        summarize_replications([row(1)])
