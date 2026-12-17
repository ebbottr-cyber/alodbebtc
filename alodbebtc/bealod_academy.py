"""Academy report contract; no training or execution side effects."""
from .bealod_performance import rank_strategies

def academy_report(histories, cutoff):
    if type(cutoff) is not int or cutoff <= 0:
        raise ValueError("Invalid evaluation cutoff")
    result = rank_strategies(histories, cutoff)
    return {
        "schema_version": 1,
        "engine": "bealod",
        "evaluated_before": cutoff,
        "mode": "SHADOW_ONLY",
        "real_orders_allowed": False,
        "promotion_allowed": False,
        "training_enabled": False,
        "status": "RESEARCH_READY" if result["ranked"] else "INSUFFICIENT_QUALIFIED_OUTCOMES",
        "ranked": result["ranked"],
        "strategies": {
            name: {key: str(value) if hasattr(value, "is_finite") else value
                   for key, value in summary.items()}
            for name, summary in result["summaries"].items()
        },
    }
