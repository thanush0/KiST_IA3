from datetime import date, datetime, timezone

import pytest

from app.db import Base, engine, SessionLocal
from app.models import Agent, Activity
from app.aggregation import aggregate_user_day


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        yield session
    Base.metadata.drop_all(bind=engine)


def add_activity(db, event_id, event_type, metadata, timestamp, user_id="test-user", computer_id="PC-01"):
    db.add(Activity(
        event_id=event_id,
        agent_id="test-agent",
        computer_id=computer_id,
        user_id=user_id,
        event_type=event_type,
        event_timestamp=timestamp,
        metadata_json=metadata,
    ))
    db.commit()


def test_empty_day_is_not_ready_for_v3(db):
    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["event_count"] == 0
    assert result["ready_for_v3"] is False
    assert result["missing_features"]
    assert result["unsupported"]


def test_login_interval_counts_are_aggregated_but_not_treated_as_exact_times(db):
    add_activity(
        db,
        "login-1",
        "LOGIN_ACTIVITY",
        {"interval_counts": {"login_success": 3, "login_failure": 2}},
        datetime(2026, 11, 25, 10, tzinfo=timezone.utc),
    )

    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["features"]["logon_count"] == 3
    assert result["observed"]["logon_count"] is True
    assert result["ready_for_v3"] is False
    assert "after_hours_count" in result["missing_features"]


def test_activity_from_another_day_is_excluded(db):
    add_activity(
        db,
        "login-previous-day",
        "LOGIN_ACTIVITY",
        {"interval_counts": {"login_success": 8}},
        datetime(2026, 11, 24, 10, tzinfo=timezone.utc),
    )

    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["event_count"] == 0
    assert result["features"]["logon_count"] == 0


def test_other_users_activity_is_excluded(db):
    add_activity(
        db,
        "other-user-login",
        "LOGIN_ACTIVITY",
        {"interval_counts": {"login_success": 9}},
        datetime(2026, 11, 25, 10, tzinfo=timezone.utc),
        user_id="different-user",
    )

    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["event_count"] == 0
    assert result["features"]["logon_count"] == 0


def test_invalid_user_id_is_rejected(db):
    with pytest.raises(ValueError, match="non-null user_id"):
        aggregate_user_day(db, None, date(2026, 11, 25))


def test_feature_status_distinguishes_unavailable_and_unvalidated(db):
    add_activity(
        db,
        "status-login-1",
        "LOGIN_ACTIVITY",
        {"interval_counts": {"login_success": 2}},
        datetime(2026, 11, 25, 10, tzinfo=timezone.utc),
    )
    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["feature_status"]["logon_count"] == "observed"
    assert result["feature_status"]["after_hours_count"] == "unavailable"
    assert result["feature_status"]["usb_connect_count"] == "unavailable"
    assert result["ready_for_v3"] is False


def test_unique_pc_count_requires_a_known_computer_id(db):
    add_activity(
        db,
        "unknown-pc-event",
        "SYSTEM_ACTIVITY",
        {},
        datetime(2026, 11, 25, 10, tzinfo=timezone.utc),
        computer_id="",
    )
    result = aggregate_user_day(db, "test-user", date(2026, 11, 25))

    assert result["features"]["unique_pc_count"] == 0
    assert result["observed"]["unique_pc_count"] is False
    assert result["feature_status"]["unique_pc_count"] == "not_observed"
