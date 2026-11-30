"""Single registry of dashboard pages: grouping, icons and the permission each needs.
The backend enforces permissions too; this only decides which links the sidebar shows."""
import streamlit as st

# (group, title, file, material icon, permission, url_path)
_SPEC = [
    ("Monitor", "Overview", "views/overview.py", ":material/space_dashboard:", "view_dashboard", "overview"),
    ("Monitor", "Activity monitoring", "views/activity_monitoring.py", ":material/monitoring:", "view_activity", "activity"),
    ("Monitor", "Lab computers", "views/lab_computers.py", ":material/computer:", "view_dashboard", "computers"),
    ("Investigate", "Security alerts", "views/security_alerts.py", ":material/notifications_active:", "view_alerts", "alerts"),
    ("Investigate", "Threat detection", "views/threat_detection.py", ":material/shield_question:", "view_detections", "detections"),
    ("Investigate", "Behaviour analysis", "views/behaviour_analysis.py", ":material/ssid_chart:", "view_behaviour", "behaviour"),
    ("Insight", "Model performance", "views/model_performance.py", ":material/model_training:", "view_models", "models"),
    ("Insight", "Reports", "views/reports.py", ":material/summarize:", "generate_reports", "reports"),
    ("Administer", "User management", "views/user_management.py", ":material/group:", "view_dashboard", "users"),
    ("Administer", "System configuration", "views/system_configuration.py", ":material/tune:", "view_config", "configuration"),
    ("Administer", "Audit logs", "views/audit_logs.py", ":material/history:", "view_audit", "audit"),
]


def login_page():
    return st.Page("views/login.py", title="Sign in", icon=":material/lock:", url_path="login", default=True)


def dashboard_pages():
    """-> list of (group, st.Page, permission)"""
    return [(g, st.Page(f, title=t, icon=i, url_path=u, default=(u == "overview")), p) for g, t, f, i, p, u in _SPEC]


def section_of(title: str) -> str:
    return next((g for g, t, *_ in _SPEC if t == title), "")
