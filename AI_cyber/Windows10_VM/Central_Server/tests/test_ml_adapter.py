"""ML adapter tests. These use a TOY model fitted on random numbers purely to exercise the loading/inference mechanics.
They say NOTHING about detection quality; no trained insider-threat model is shipped with the project."""
import hashlib, json, importlib
import numpy as np, joblib, pytest
from datetime import datetime, timezone
from sklearn.tree import DecisionTreeClassifier

def make(tmp_path, meta=True, positive=("1",)):
    # Cleanly separable toy data (label == feature `a`): exercises adapter mechanics only, not model quality.
    X = np.array([[0, 0], [0, 1], [1, 0], [1, 1]] * 10, dtype=float); y = X[:, 0].astype(int)
    mp = tmp_path / "m.joblib"; joblib.dump(DecisionTreeClassifier(random_state=0).fit(X, y), mp)
    jp = tmp_path / "m.json"
    if meta: jp.write_text(json.dumps({"feature_names": ["a", "b"], "model_name": "toy", "model_version": "t1", "positive_labels": list(positive), "metrics": {"note": "supplied"}}))
    return mp, jp

def fresh(monkeypatch, mp, jp, sha=""):
    from app import config, detection, engine
    monkeypatch.setattr(config.settings, "model_path", str(mp)); monkeypatch.setattr(config.settings, "model_metadata_path", str(jp) if jp else "")
    monkeypatch.setattr(config.settings, "model_sha256", sha)
    det = detection.Detector(); monkeypatch.setattr(engine, "detector", det); return det, engine

def event(md=None, et="SYSTEM_ACTIVITY"):
    from app.schemas import EventIn
    return EventIn(agent_id="a", computer_id="c", timestamp=datetime.now(timezone.utc), event_type=et, metadata=md or {})

def test_model_without_metadata_is_rejected_not_fatal(tmp_path, monkeypatch):
    mp, _ = make(tmp_path, meta=False)
    det, eng = fresh(monkeypatch, mp, None)
    assert not det.available and det.load_error
    assert eng.analyse(event())["model_name"] == "Rules baseline"   # ingestion keeps working

def test_hash_pin_blocks_tampered_artifact(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    ok, _ = fresh(monkeypatch, mp, jp, sha=hashlib.sha256(mp.read_bytes()).hexdigest()); assert ok.available
    bad, _ = fresh(monkeypatch, mp, jp, sha="0" * 64); assert not bad.available and bad.load_error == "ModelHashMismatch"

def test_inference_failure_falls_back_to_rules(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    det, eng = fresh(monkeypatch, mp, jp)
    monkeypatch.setattr(det, "predict", lambda f: (_ for _ in ()).throw(ValueError("shape mismatch")))
    r = eng.analyse(event({"sensitive_files_accessed": 9}, "SENSITIVE_RESOURCE_ACCESS"))
    assert r["model_name"] == "Rules baseline" and r["risk_score"] >= 35

def test_model_label_in_positive_labels_creates_alert_level_score(tmp_path, monkeypatch):
    mp, jp = make(tmp_path)
    det, eng = fresh(monkeypatch, mp, jp)
    r = eng.analyse(event({"a": 1.0, "b": 0.0}))     # toy model: label == a
    assert r["model_name"] == "toy" and r["predicted_class"] == "1"
    from app.config import settings; assert r["risk_score"] >= settings.alert_min_score and any("Model flagged" in x for x in r["risk_reasons"])
    r0 = eng.analyse(event({"a": 0.0, "b": 0.0}))
    assert r0["predicted_class"] == "0" and r0["risk_score"] < 35
