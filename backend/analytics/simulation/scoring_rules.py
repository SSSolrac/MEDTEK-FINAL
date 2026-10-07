"""Manuscript-authoritative metadata; normalization approval is separate."""
from copy import deepcopy

WEIGHTS = {
    'TOTAL_LOGISTICS_COST': 30,
    'DELIVERY_SERVICE_LEVEL_OTIF': 20,
    'LEAD_TIME': 15,
    'ORDER_FULFILLMENT_RATE': 15,
    'PRODUCT_AVAILABILITY': 10,
    'STOCKOUT_EVENT_RATE': 5,
    'RESOURCE_UTILIZATION': 5,
}
DIRECTIONS = {
    'TOTAL_LOGISTICS_COST': 'LOWER', 'DELIVERY_SERVICE_LEVEL_OTIF': 'HIGHER',
    'LEAD_TIME': 'LOWER', 'ORDER_FULFILLMENT_RATE': 'HIGHER',
    'PRODUCT_AVAILABILITY': 'HIGHER', 'STOCKOUT_EVENT_RATE': 'LOWER',
    'RESOURCE_UTILIZATION': 'TARGET_RANGE',
}
BENCHMARKS = {
    'DELIVERY_SERVICE_LEVEL_OTIF': {'minimum': 90},
    'ORDER_FULFILLMENT_RATE': {'minimum': 95},
    'STOCKOUT_EVENT_RATE': {'maximum': 5},
    'PRODUCT_AVAILABILITY': {'minimum': 90},
    'RESOURCE_UTILIZATION': {'minimum': 75, 'maximum': 85},
}


def manuscript_rule():
    """New independent configuration object; no inferred/fabricated scales."""
    return {
        'scoring_rule_version': 'MANUSCRIPT_WEIGHTED_V1',
        'status': 'NOT_CONFIGURED',
        'provenance': 'MANUSCRIPT_WEIGHTS_AND_REVISION_GUIDANCE',
        'missing_kpi_policy': 'REQUIRE_ALL_SEVEN_NO_REWEIGHTING',
        'notes': 'Weights/directions are specified; fixed common normalization rules require explicit configuration and approval.',
        'items': [{
            'kpi_code': code, 'weight': weight, 'direction': DIRECTIONS[code],
            'normalization_method': None, 'normalization_parameters': {},
            'normalization_status': 'NOT_CONFIGURED',
            'normalization_provenance': None,
            'benchmark': deepcopy(BENCHMARKS.get(code)),
            'benchmark_provenance': 'MANUSCRIPT_PROPOSED_BENCHMARK' if code in BENCHMARKS else None,
            'provenance': 'MANUSCRIPT_WEIGHTS_USER_SPECIFIED',
            'notes': 'No approved fixed reference scale has been supplied.',
        } for code, weight in WEIGHTS.items()],
    }
