from app.shadow import evaluate_shadow


FEATURES = [
    "logon_count", "logoff_count", "unique_pc_count",
    "after_hours_count", "usb_connect_count", "usb_disconnect_count",
    "file_event_count", "logon_count_previous_avg",
    "logoff_count_previous_avg", "unique_pc_count_previous_avg",
    "after_hours_count_previous_avg", "usb_connect_count_previous_avg",
    "usb_disconnect_count_previous_avg", "file_event_count_previous_avg",
    "after_hours_count_change", "usb_connect_count_change",
    "file_event_count_change", "unique_pc_count_change",
    "after_hours_count_change_history_missing",
    "usb_connect_count_change_history_missing",
    "file_event_count_change_history_missing",
    "unique_pc_count_change_history_missing",
]


class FakeModel:
    available = True
    metadata = {"feature_names": FEATURES}

    def __init__(self, result=None):
        self.result = result
        self.called = False

    def predict_probability(self, features):
        self.called = True
        return self.result


def valid_aggregation():
    return {
        "ready_for_v3": True,
        "features": {name: 1 for name in FEATURES},
    }


def test_incomplete_aggregation_never_calls_model():
    model = FakeModel()
    result = evaluate_shadow({"ready_for_v3": False}, model)
    assert result["status"] == "not_ready"
    assert not model.called


def test_invalid_features_are_rejected():
    model = FakeModel()
    data = valid_aggregation()
    data["features"] = None
    result = evaluate_shadow(data, model)
    assert result["status"] == "rejected"
    assert not model.called


def test_unavailable_model_is_not_called():
    model = FakeModel()
    model.available = False
    result = evaluate_shadow(valid_aggregation(), model)
    assert result["status"] == "model_unavailable"
    assert not model.called


def test_validated_22_features_are_scored_without_alert_side_effects():
    model = FakeModel({"probability": 0.72, "class": 1})
    result = evaluate_shadow(valid_aggregation(), model)
    assert result["status"] == "shadow_scored"
    assert result["prediction"]["probability"] == 0.72
    assert "no production alert created" in result["reason"]
    assert model.called


def test_missing_feature_is_rejected():
    model = FakeModel()
    data = valid_aggregation()
    data["features"].pop(FEATURES[0])
    result = evaluate_shadow(data, model)
    assert result["status"] == "rejected"
    assert not model.called


def test_extra_feature_is_rejected():
    model = FakeModel()
    data = valid_aggregation()
    data["features"]["unapproved_feature"] = 1
    result = evaluate_shadow(data, model)
    assert result["status"] == "rejected"
    assert not model.called


def test_non_finite_feature_is_rejected():
    model = FakeModel()
    data = valid_aggregation()
    data["features"][FEATURES[0]] = float("nan")
    result = evaluate_shadow(data, model)
    assert result["status"] == "rejected"
    assert not model.called


def test_boolean_feature_is_rejected():
    model = FakeModel()
    data = valid_aggregation()
    data["features"][FEATURES[0]] = True
    result = evaluate_shadow(data, model)
    assert result["status"] == "rejected"
    assert not model.called
