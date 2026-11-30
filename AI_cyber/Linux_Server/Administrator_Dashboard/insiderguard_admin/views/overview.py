import pandas as pd, streamlit as st
from components.sidebar import setup_page, live
from components import charts, metric_cards, tables, header
from services import dashboard_service
setup_page("Overview", "Live status of laboratory monitoring and ML detections.", "view_dashboard")
_, pc = st.columns([4, 1])
days = pc.selectbox("Period", [1, 7, 30, 90], index=1, format_func=lambda d: f"Last {d} day{'s' if d != 1 else ''}", label_visibility="collapsed")


def render():
    d = dashboard_service.overview(days); s = dashboard_service.system_status()
    if not d: return
    k = d["kpis"]
    metric_cards.posture(k["open_alerts"], k["high_risk_alerts"], d["alerts_by_severity"])
    lab = metric_cards.ledger_html("Laboratory", [("Registered users", k["registered_users"]), ("Lab computers", k["total_computers"]),
                                                  ("Online", k["online_computers"], "ok"), ("Offline", k["offline_computers"], "bad")])
    det = metric_cards.ledger_html("Detections in period", [("Activity events", f'{k["total_events"]:,}'), ("Normal", k["normal_detections"], "ok"),
                                                            ("Suspicious", k["suspicious_detections"], "warn")])
    st.markdown(f'<div class="ig-ledger-row">{lab}{det}</div>', unsafe_allow_html=True)
    if s:
        srv_ok = s["server"] == "ok" or str(s["server"]).lower() in ("online", "running", "healthy", "connected")
        model = "Model loaded" if s["model_loaded"] else "Model not loaded"
        st.markdown(f'<div class="ig-health"><span><i class="ig-dot {"ok" if srv_ok else "warn"}"></i>Server {s["server"]}</span>'
                    f'<span><i class="ig-dot ok"></i>Database {s["database"]} ({s["database_dialect"]})</span>'
                    f'<span><i class="ig-dot {"ok" if s["model_loaded"] else "warn"}"></i>{model}</span>'
                    f'<span class="ig-health-last">Last telemetry: {s["last_event_at"] or "none received"}</span></div>', unsafe_allow_html=True)
    if k["total_events"] == 0 and k["total_computers"] == 0:
        st.info("No live telemetry received. Register a laboratory computer and start its agent to see data here.")
    st.markdown('<div class="ig-h2">Detection analytics</div>', unsafe_allow_html=True)
    ev = pd.DataFrame(d["events_by_day"]); al = pd.DataFrame(d["alerts_by_day"])
    a, b = st.columns([2, 1])
    with a: charts.lines(ev.groupby("date", as_index=False)["count"].sum() if not ev.empty else ev, "date", "count", title="Activity events per day", key="ov3")
    with b: charts.pie({"Normal": k["normal_detections"], "Suspicious": k["suspicious_detections"]}, "Normal vs suspicious detections", {"Normal": "#2F9E6B", "Suspicious": "#E8590C"}, "ov1")
    a, b, c = st.columns([1, 1, 1])
    with a: charts.lines(al.groupby("date", as_index=False)["count"].sum() if not al.empty else al, "date", "count", title="Alerts over time", key="ov5")
    with b: charts.bar(d["alert_categories"], "Top suspicious activity categories", horizontal=True, key="ov4")
    with c: charts.pie(d["computer_status"], "Computer connection status", key="ov6")
    st.markdown('<div class="ig-h2">Investigation queue</div>', unsafe_allow_html=True)
    if True:
        st.markdown('<div class="ig-h3">Recent alerts</div>', unsafe_allow_html=True)
        tables.show_table(d["recent_alerts"], ["alert_id", "created_at", "user_id", "computer_id", "category", "severity", "status"], "No alerts yet.")
    if True:
        st.markdown('<div class="ig-h3" style="margin-top:1.4rem">Recent activity</div>', unsafe_allow_html=True)
        tables.show_table(d["recent_events"], ["event_id", "timestamp", "user_id", "computer_id", "category", "description"], "No activity events received.")
    header.last_updated()


live(render)()
