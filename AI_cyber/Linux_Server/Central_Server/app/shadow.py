"""Isolated V3 shadow inference. Never creates or changes production alerts."""

import math

from .detection import detector


def evaluate_shadow(aggregation, model=None):
    """Evaluate a validated daily aggregation without alert side effects."""
    model = model or detector

    if not isinstance(aggregation, dict):
        return {
            "status": "rejected",
            "reason": "Aggregation must be a dictionary.",
            "prediction": None,
        }

    if aggregation.get("ready_for_v3") is not True:
        return {
            "status": "not_ready",
            "reason": aggregation.get(
                "reason", "Daily features are not validated for V3."
            ),
            "prediction": None,
        }

    if not model.available:
        return {
            "status": "model_unavailable",
            "reason": "V3 model is not loaded.",
            "prediction": None,
        }

    features = aggregation.get("features")
    names = model.metadata.get("feature_names", [])

    if not isinstance(features, dict):
        return {
            "status": "rejected",
            "reason": "Features must be a dictionary.",
            "prediction": None,
        }

    if not isinstance(names, list) or len(names) != 22 or len(set(names)) != 22:
        return {
            "status": "rejected",
            "reason": "Model metadata does not define exactly 22 unique features.",
            "prediction": None,
        }

    missing = [name for name in names if name not in features]
    extra = [name for name in features if name not in names]

    if missing or extra:
        return {
            "status": "rejected",
            "reason": f"Feature mismatch. Missing: {missing}; extra: {extra}",
            "prediction": None,
        }

    for name in names:
        value = features[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return {
                "status": "rejected",
                "reason": f"Feature must be numeric: {name}",
                "prediction": None,
            }
        if not math.isfinite(float(value)):
            return {
                "status": "rejected",
                "reason": f"Feature must be finite: {name}",
                "prediction": None,
            }

    try:
        result = model.predict_probability(features)
    except (TypeError, ValueError) as exc:
        return {
            "status": "rejected",
            "reason": str(exc),
            "prediction": None,
        }

    if result is None:
        return {
            "status": "model_unavailable",
            "reason": "V3 did not return a prediction.",
            "prediction": None,
        }

    return {
        "status": "shadow_scored",
        "reason": "Experimental result only; no production alert created.",
        "prediction": result,
    }
