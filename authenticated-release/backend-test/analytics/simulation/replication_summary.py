"""Summarize supplied independent simulation results without running a model."""
from decimal import Decimal, InvalidOperation
from statistics import mean, stdev


def summarize_replications(records):
    """Summarize paired scenario results for one workload and metric.

    Each record identifies its run, workload, metric and two scenario seeds.
    Seeds must not be reused across pairs. A pair may share a seed.
    No distribution is assumed.
    """
    records = list(records)
    if len(records) < 2:
        raise ValueError("At least two independent results are required")
    run_ids, used_seeds = set(), set()
    workload = metric = None
    central, decentral = [], []
    for row in records:
        run_id = row["run_id"]
        current_workload, current_metric = row["workload_hash"], row["metric"]
        a, b = row["central_seed"], row["decentral_seed"]
        if not isinstance(run_id, str) or not run_id or not isinstance(current_workload, str) or not current_workload or not isinstance(current_metric, str) or not current_metric:
            raise ValueError("Run, workload and metric identifiers are required")
        if type(a) is not int or type(b) is not int or a < 0 or b < 0:
            raise ValueError("Nonnegative integer seeds are required")
        if run_id in run_ids or a in used_seeds or b in used_seeds:
            raise ValueError("Duplicate run or repeated scenario seed")
        if workload is not None and (current_workload, current_metric) != (workload, metric):
            raise ValueError("Results must share a workload and metric")
        workload, metric = current_workload, current_metric
        run_ids.add(run_id)
        used_seeds.update((a, b))
        try:
            x, y = Decimal(str(row["central_value"])), Decimal(str(row["decentral_value"]))
        except InvalidOperation:
            raise ValueError("Metric values must be finite numbers") from None
        if not x.is_finite() or not y.is_finite():
            raise ValueError("Metric values must be finite numbers")
        central.append(x)
        decentral.append(y)

    def describe(values):
        deviation = stdev(values)
        return {"mean": str(mean(values)), "sample_sd": str(deviation),
                "standard_error": str(deviation / Decimal(len(values)).sqrt()),
                "min": str(min(values)), "max": str(max(values))}

    return {"count": len(records), "workload_hash": workload, "metric": metric,
            "centralized": describe(central), "decentralized": describe(decentral),
            "paired_central_minus_decentral": describe([a - b for a, b in zip(central, decentral)]),
            "distribution_assumption": None}
