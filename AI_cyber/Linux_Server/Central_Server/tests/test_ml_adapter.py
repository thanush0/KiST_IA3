import hashlib
import json

import joblib
import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier

FEATURES = [
    "logon_count", "logoff_count", "unique_pc_count", "after_hours_count",
    "usb_connect_count", "usb_disconnect_count", "file_event_count",
    "logon_count_previous_avg", "logoff_count_previous_avg",
    "unique_pc_count_previous_avg", "after_hours_count_previous_avg",
    "usb_connect_count_previous_avg", "usb_disconnect_count_previous_avg",
    "file_event_count_previous_avg", "after_hours_count_change",
    "usb_connect_count_change", "file_event_count_change",
    "unique_pc_count_change",
    "after_hours_count_change_history_missing",
    "usb_connect_count_change_history_missing",
    "file_event_count_change_history_missing",
    "unique_pc_count_change_history_missing",
]


def make(tmp_path):
    X = np.array([
        [0.0] * 22,
        [1.0] * 22,
        [0.2] * 22,
        [0.8] * 22,
    ])
    y = np.array([0, 1, 0, 1])
    model = RandomForestClassifier(n_estimators=5, random_state=42).fit(X, y)

    model_path = tmp_path / "model.joblib"
    metadata_path = tmp_path / "metadata.json"
    joblib.dump(model, model_path)

    metadata = {
        "feature_names": FEATURES,
        "model_name": "toy-v3",
        "model_version": "test",
        "classification_threshold": 0.5,
        "positive_labels": [1],
    }
    metadata_path.write_text(json.dumps(metadata))
    return model_path, metadata_path


def fresh(monkeypatch, model_path, metadata_path, sha=None):
    from app import config, detection

    blob_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    monkeypatch.setattr(config.settings, "model_path", str(model_path))
    monkeypatch.setattr(
        config.settings, "model_metadata_path", str(metadata_path)
    )
    monkeypatch.setattr(
        config.settings, "model_sha256", blob_hash if sha is None else sha
    )
    return detection.Detector()


def valid_features(value=0.5):
    return {name: value for name in FEATURES}


def test_model_loads_with_valid_hash_and_v3_metadata(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp)
    assert detector.available
    assert detector.load_error is None
    assert detector.metadata["model_name"] == "toy-v3"


def test_hash_pin_blocks_tampered_artifact(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp, sha="0" * 64)
    assert not detector.available
    assert detector.load_error == "ModelHashMismatch"


def test_missing_metadata_is_rejected_without_crashing(tmp_path, monkeypatch):
    mp, _ = make(tmp_path)
    from app import config, detection
    monkeypatch.setattr(config.settings, "model_path", str(mp))
    monkeypatch.setattr(config.settings, "model_metadata_path", "")
    monkeypatch.setattr(
        config.settings, "model_sha256",
        hashlib.sha256(mp.read_bytes()).hexdigest()
    )
    detector = detection.Detector()
    assert not detector.available
    assert detector.load_error == "MissingMetadataPath"


def test_duplicate_feature_names_are_rejected(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    metadata = json.loads(jp.read_text())
    metadata["feature_names"][1] = metadata["feature_names"][0]
    jp.write_text(json.dumps(metadata))
    detector = fresh(monkeypatch, mp, jp)
    assert not detector.available
    assert detector.load_error == "InvalidV3FeatureNames"


def test_wrong_feature_count_is_rejected(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    metadata = json.loads(jp.read_text())
    metadata["feature_names"] = FEATURES[:2]
    jp.write_text(json.dumps(metadata))
    detector = fresh(monkeypatch, mp, jp)
    assert not detector.available
    assert detector.load_error == "InvalidV3FeatureNames"


def test_missing_features_are_rejected(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp)
    features = valid_features()
    features.pop(FEATURES[0])
    with pytest.raises(ValueError, match="Missing required"):
        detector.predict_probability(features)


def test_non_numeric_features_are_rejected(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp)
    features = valid_features()
    features[FEATURES[0]] = "invalid"
    with pytest.raises(ValueError, match="must be numeric"):
        detector.predict_probability(features)


def test_non_finite_features_are_rejected(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp)
    features = valid_features()
    features[FEATURES[0]] = float("nan")
    with pytest.raises(ValueError, match="must be finite"):
        detector.predict_probability(features)


def test_probability_prediction_returns_expected_fields(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    detector = fresh(monkeypatch, mp, jp)
    result = detector.predict_probability(valid_features())
    assert result is not None
    assert result["class"] in (0, 1)
    assert 0.0 <= result["probability"] <= 1.0
    assert result["threshold"] == 0.5
    assert result["model_name"] == "toy-v3"
    assert result["model_version"] == "test"
    assert result["inference_ms"] >= 0


def test_rules_engine_does_not_call_v3_for_individual_events(monkeypatch):
    from datetime import datetime, timezone
    from app import engine, detection
    from app.schemas import EventIn

    calls = []

    def forbidden_v3_call(features):
        calls.append(features)
        raise AssertionError("V3 must not receive individual event metadata")

    monkeypatch.setattr(
        detection.detector,
        "predict_probability",
        forbidden_v3_call,
    )

    event = EventIn(
        agent_id="test-agent",
        computer_id="test-computer",
        timestamp=datetime.now(timezone.utc),
        event_type="LOGIN_ACTIVITY",
        metadata={"interval_counts": {"login_failure": 5}},
    )

    result = engine.analyse(event)

    assert calls == []
    assert result["model_name"] == "Rules baseline"
    assert result["risk_score"] >= 35
    assert result["predicted_class"] == "Suspicious Activity"
