"""Daily user activity aggregation for InsiderGuard V3.

Only observed values are aggregated. Unsupported CERT-equivalent
features are marked unavailable; they are never fabricated as zero.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .config import settings
from .models import Activity


BASE_FEATURES = (
    "logon_count",
    "logoff_count",
    "unique_pc_count",
    "after_hours_count",
    "usb_connect_count",
    "usb_disconnect_count",
    "file_event_count",
)

CHANGE_FEATURES = (
    "after_hours_count",
    "usb_connect_count",
    "file_event_count",
    "unique_pc_count",
)


def _number(value):
    try:
        result = float(value or 0)
        return result if result >= 0 else 0.0
    except (TypeError, ValueError):
        return 0.0


def aggregate_user_day(db, user_id, day):
    """Aggregate one pseudonymous user's activity for one local date.

    day must be a datetime.date object in aggregation_timezone.
    Returns feature values and explicit readiness diagnostics.
    """
    if not user_id:
        raise ValueError("A non-null user_id is required")

    tz = ZoneInfo(settings.aggregation_timezone)
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = start + timedelta(days=1)

    start_utc = start.astimezone(ZoneInfo("UTC"))
    end_utc = end.astimezone(ZoneInfo("UTC"))

    rows = db.execute(
        select(Activity).where(
            Activity.user_id == user_id,
            Activity.event_timestamp >= start_utc,
            Activity.event_timestamp < end_utc,
        ).order_by(Activity.event_timestamp)
    ).scalars().all()

    known_computers = {
        str(r.computer_id).strip()
        for r in rows
        if r.computer_id and str(r.computer_id).strip()
    }

    values = {
        "logon_count": 0.0,
        "unique_pc_count": float(len(known_computers)),
        "after_hours_count": 0.0,
        "usb_connect_count": 0.0,
        "usb_disconnect_count": 0.0,
        "file_event_count": 0.0,
    }

    observed = {
        "logon_count": False,
        "unique_pc_count": bool(known_computers),
        "after_hours_count": False,
        "usb_connect_count": False,
        "usb_disconnect_count": False,
        "file_event_count": False,
    }

    unsupported = {
        "logoff_count": "Collector does not provide logoff counts",
        "after_hours_count": (
            "Collector reports interval counters, not individual login timestamps"
        ),
        "usb_connect_count": (
            "Mounted-volume events are not equivalent to CERT device events"
        ),
        "usb_disconnect_count": (
            "Mounted-volume events are not equivalent to CERT device events"
        ),
        "file_event_count": (
            "No file activity records are currently available"
        ),
    }

    for row in rows:
        timestamp = row.event_timestamp.astimezone(tz)
        metadata = row.metadata_json or {}
        if not isinstance(metadata, dict):
            metadata = {}

        # Do not count collector report timestamps as user activity.
        # The reporting time is not necessarily the original event time.

        if row.event_type == "LOGIN_ACTIVITY":
            counts = metadata.get("interval_counts", {})
            if isinstance(counts, dict):
                if "login_success" in counts:
                    values["logon_count"] += _number(counts["login_success"])
                    observed["logon_count"] = True

        elif row.event_type == "USB_ACTIVITY":
            if "connected_count" in metadata:
                values["usb_connect_count"] += _number(
                    metadata["connected_count"]
                )
                observed["usb_connect_count"] = True
            if "disconnected_count" in metadata:
                values["usb_disconnect_count"] += _number(
                    metadata["disconnected_count"]
                )
                observed["usb_disconnect_count"] = True

        elif row.event_type == "USB_CONNECTED":
            values["usb_connect_count"] += 1.0
            observed["usb_connect_count"] = True

        elif row.event_type == "FILE_ACTIVITY":
            counts = metadata.get("interval_counts", {})
            if isinstance(counts, dict):
                keys = ("created", "modified", "deleted")
                if any(key in counts for key in keys):
                    values["file_event_count"] += sum(
                        _number(counts.get(key, 0)) for key in keys
                    )
                    observed["file_event_count"] = True

    missing = [
        name for name in BASE_FEATURES
        if not observed.get(name, False)
    ]
    feature_status = {}
    for name in BASE_FEATURES:
        if observed.get(name, False) and name in unsupported:
            feature_status[name] = "observed_unvalidated"
        elif observed.get(name, False):
            feature_status[name] = "observed"
        elif name in unsupported:
            feature_status[name] = "unavailable"
        else:
            feature_status[name] = "not_observed"

    return {
        "user_id": user_id,
        "date": day.isoformat(),
        "event_count": len(rows),
        "features": values,
        "observed": observed,
        "feature_status": feature_status,
        "unsupported": unsupported,
        "missing_features": sorted(set(missing)),
        "ready_for_v3": False,
        "reason": (
            "Historical daily baseline and all required features "
            "must be validated before V3 inference."
        ),
    }
