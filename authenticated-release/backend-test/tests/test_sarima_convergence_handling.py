from analytics.forecasting.optimized_sarima_selection import (
    get_sarima_convergence_status
)


class ConvergedResult:
    mle_retvals = {
        "converged": True,
        "warnflag": 0,
        "iterations": 10
    }


class NonConvergedResult:
    mle_retvals = {
        "converged": False,
        "warnflag": 1,
        "iterations": 200
    }


class UnknownResult:
    pass


converged, reason = get_sarima_convergence_status(
    ConvergedResult()
)

assert converged is True
assert reason == "converged"


converged, reason = get_sarima_convergence_status(
    NonConvergedResult()
)

assert converged is False
assert "warnflag=1" in reason


converged, reason = get_sarima_convergence_status(
    UnknownResult()
)

assert converged is False
assert "missing mle_retvals" in reason


print(
    "SARIMA CONVERGENCE HANDLING UNIT TEST PASSED"
)
