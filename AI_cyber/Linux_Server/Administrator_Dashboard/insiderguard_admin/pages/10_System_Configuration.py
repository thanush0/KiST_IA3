import streamlit as st
from components.sidebar import setup_page
from services import api_client as api
setup_page("System Configuration", "Validated settings stored in the backend; changes are audit-logged", "view_config")
if api.is_central():
    r = api.try_get("/system/config"); s = api.try_get("/system/status")
    if s: c = st.columns(3); c[0].metric("Database", s["database"]); c[1].metric("Dialect", s["database_dialect"]); c[2].metric("Computers online", s["computers_online"])
    if r: st.info("Read-only: the Central Server is configured through its environment (.env), not from the dashboard."); st.json(r["config"]["server"])
    st.stop()
r = api.try_get("/system/config"); s = api.try_get("/system/status")
if not r: st.stop()
cfg, editable = r["config"], r["editable"]
if s:
    c = st.columns(4); c[0].metric("Database", s["database"]); c[1].metric("Dialect", s["database_dialect"]); c[2].metric("Model loaded", str(s["model_loaded"])); c[3].metric("Computers online", s["computers_online"])
    st.caption(f'Active model: {s["model"]["name"]} v{s["model"]["version"]}')
if not editable: st.info("Security-sensitive settings can be changed by Super Administrators only.")
with st.form("cfg"):
    v = {}
    v["system_name"] = st.text_input("System name", cfg["system_name"], disabled=not editable)
    v["monitoring_enabled"] = st.checkbox("Monitoring enabled (global)", cfg["monitoring_enabled"], disabled=not editable)
    a, b = st.columns(2)
    v["heartbeat_interval_seconds"] = a.number_input("Agent heartbeat interval (s)", 10, 3600, int(cfg["heartbeat_interval_seconds"]), disabled=not editable)
    v["offline_after_missed_heartbeats"] = b.number_input("Mark offline after missed heartbeats", 1, 20, int(cfg["offline_after_missed_heartbeats"]), disabled=not editable)
    v["event_retention_days"] = a.number_input("Event retention (days)", 7, 3650, int(cfg["event_retention_days"]), disabled=not editable)
    v["dashboard_refresh_seconds"] = b.number_input("Dashboard refresh (s)", 5, 600, int(cfg["dashboard_refresh_seconds"]), disabled=not editable)
    v["detection_window_hours"] = a.number_input("Detection window (hours)", 1, 168, int(cfg["detection_window_hours"]), disabled=not editable)
    st.markdown("**Risk & alert thresholds**")
    v["risk_medium_threshold"] = a.slider("MEDIUM risk from score", 0.0, 1.0, float(cfg["risk_medium_threshold"]), 0.05, disabled=not editable)
    v["risk_high_threshold"] = b.slider("HIGH risk from score", 0.0, 1.0, float(cfg["risk_high_threshold"]), 0.05, disabled=not editable)
    v["alert_min_risk"] = a.slider("Create alert at score ≥", 0.0, 1.0, float(cfg["alert_min_risk"]), 0.05, disabled=not editable)
    v["critical_enabled"] = b.checkbox("Enable CRITICAL severity", cfg["critical_enabled"], disabled=not editable)
    v["critical_threshold"] = b.slider("CRITICAL from score", 0.0, 1.0, float(cfg["critical_threshold"]), 0.05, disabled=not editable)
    v["notifications_enabled"] = st.checkbox("In-dashboard notifications enabled", cfg["notifications_enabled"], disabled=not editable)
    if st.form_submit_button("Save configuration", type="primary", disabled=not editable):
        changed = {k: x for k, x in v.items() if x != cfg[k]}
        if not changed: st.info("No changes.")
        else:
            try: api.patch("/system/config", {"values": changed}); st.session_state["refresh_seconds"] = v["dashboard_refresh_seconds"]; st.success("Saved."); st.rerun()
            except api.APIError as e: st.error(str(e))
