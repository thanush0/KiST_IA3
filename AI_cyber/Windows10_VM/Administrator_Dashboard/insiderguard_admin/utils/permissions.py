"""Role -> permission map. Enforced by the backend (backend/deps.py); the UI only mirrors it."""
PERMISSIONS = [
    "view_dashboard", "manage_computers", "manage_users", "view_activity", "view_detections",
    "run_detection", "view_alerts", "manage_alerts", "view_behaviour", "view_models",
    "generate_reports", "view_config", "manage_config", "view_audit",
]
_VIEW = ["view_dashboard", "view_activity", "view_detections", "view_alerts", "view_behaviour",
         "view_models", "view_config", "view_audit"]
ROLE_PERMISSIONS = {
    "Super Administrator": list(PERMISSIONS),
    "Security Administrator": [p for p in PERMISSIONS if p != "manage_config"] + [],
    "Security Analyst": ["view_dashboard", "view_activity", "view_detections", "run_detection", "view_alerts",
                         "manage_alerts", "view_behaviour", "view_models", "generate_reports"],
    "Read-only Auditor": _VIEW + ["generate_reports"],
}
ROLE_DESCRIPTIONS = {
    "Super Administrator": "Full access including security-sensitive configuration",
    "Security Administrator": "Manage computers, users, alerts and reports; read-only configuration",
    "Security Analyst": "Investigate detections and alerts; cannot manage assets or configuration",
    "Read-only Auditor": "Read-only access including audit logs",
}


def has_permission(perms, needed: str) -> bool:
    return needed in (perms or [])
