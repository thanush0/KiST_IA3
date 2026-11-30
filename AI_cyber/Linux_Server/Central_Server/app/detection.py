"""Trusted model adapter for InsiderGuard V3.

V3 requires all 22 daily user-level features.
Individual event metadata must never be passed directly to V3.
"""
import hashlib
import io
import json
import logging
import math
import time
from pathlib import Path

import joblib
import pandas as pd

from .config import settings

log = logging.getLogger("insiderguard")


class Detector:
    def __init__(self):
        self.pipeline = None
        self.metadata = {}
        self.load_error = None

        if not settings.model_path:
            return

        try:
            blob = Path(settings.model_path).read_bytes()
            expected_hash = settings.model_sha256.lower().strip()
            actual_hash = hashlib.sha256(blob).hexdigest()

            if not expected_hash or actual_hash != expected_hash:
                raise ValueError("ModelHashMismatch")

            if not settings.model_metadata_path:
                raise ValueError("MissingMetadataPath")

            meta = json.loads(
                Path(settings.model_metadata_path).read_text()
            )
            names = meta.get("feature_names")

            if (
                not isinstance(names, list)
                or len(names) != 22
                or len(set(names)) != len(names)
                or any(not isinstance(n, str) or not n.strip() for n in names)
            ):
                raise ValueError("InvalidV3FeatureNames")

            threshold = float(meta["classification_threshold"])
            if not 0.0 <= threshold <= 1.0:
                raise ValueError("InvalidClassificationThreshold")

            self.pipeline = joblib.load(io.BytesIO(blob))
            self.metadata = meta

            if not hasattr(self.pipeline, "predict_proba"):
                raise ValueError("ModelDoesNotSupportProbabilities")

            if 1 not in list(self.pipeline.classes_):
                raise ValueError("PositiveClass1NotFound")

            log.info(
                "Loaded %s version %s with %s features",
                meta.get("model_name"),
                meta.get("model_version"),
                len(names),
            )

        except Exception as exc:
            self.pipeline = None
            self.metadata = {}
            self.load_error = (
                str(exc) if isinstance(exc, ValueError)
                else type(exc).__name__
            )
            log.error(
                "ML model not loaded (%s); using rules baseline",
                self.load_error,
            )

    @property
    def available(self):
        return self.pipeline is not None

    @property
    def threshold(self):
        return float(self.metadata.get("classification_threshold", 0.645))

    def predict_probability(self, features: dict):
        """Predict from a complete, validated daily feature dictionary."""
        if not self.available:
            return None

        if not isinstance(features, dict):
            raise ValueError("Model features must be a dictionary")

        names = self.metadata["feature_names"]
        missing = [name for name in names if name not in features]

        if missing:
            raise ValueError(
                "Missing required model features: " + ", ".join(missing)
            )

        row = {}
        for name in names:
            value = features[name]

            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Model feature must be numeric: " + name)

            if not math.isfinite(float(value)):
                raise ValueError("Model feature must be finite: " + name)

            row[name] = float(value)

        X = pd.DataFrame([row], columns=names)

        started = time.perf_counter()
        probabilities = self.pipeline.predict_proba(X)[0]
        elapsed = (time.perf_counter() - started) * 1000

        classes = list(self.pipeline.classes_)
        positive_index = classes.index(1)
        probability = float(probabilities[positive_index])

        return {
            "class": int(probability >= self.threshold),
            "probability": probability,
            "threshold": self.threshold,
            "model_name": self.metadata["model_name"],
            "model_version": self.metadata["model_version"],
            "inference_ms": elapsed,
        }


detector = Detector()
