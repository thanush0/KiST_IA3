import pandas as pd, streamlit as st
from components.sidebar import setup_page, live
from components import charts, metric_cards, tables, header
from services import dashboard_service
setup_page("Security Overview", "Live status of laboratory monitoring and ML detections", "view_dashboard")
st.markdown('<div class="ig-eyebrow">COMMAND CENTER · THREAT INTELLIGENCE</div>', unsafe_allow_html=True)
days = st.selectbox("Period", [1, 7, 30, 90], index=1, format_func=lambda d: f"Last {d} day(s)")


def render():
    d = dashboard_service.overview(days); s = dashboard_service.system_status()
    if not d: return
    k = d["kpis"]
    st.markdown("### Environment snapshot")
    metric_cards.cards([("Registered users", k["registered_users"]), ("Lab computers", k["total_computers"]), ("Online", k["online_computers"]),
                        ("Offline", k["offline_computers"]), ("Activity events", k["total_events"]),
                        ("Normal detections", k["normal_detections"]), ("Suspicious detections", k["suspicious_detections"]),
                        ("Unresolved alerts", k["open_alerts"]), ("High-risk alerts", k["high_risk_alerts"])], 5)
    if s:
        st.markdown("### Platform health")
        c = st.columns(3)
        c[0].markdown(f'Server: <span class="ig-pill ig-ok">{s["server"]}</span> · DB: {s["database"]} ({s["database_dialect"]})', unsafe_allow_html=True)
        c[1].markdown(f'ML model: <span class="ig-pill {"ig-ok" if s["model_loaded"] else "ig-warn"}">{"loaded" if s["model_loaded"] else "not loaded"}</span>', unsafe_allow_html=True)
        c[2].caption(f'Last telemetry: {s["last_event_at"] or "No live telemetry received"}')
    if k["total_events"] == 0 and k["total_computers"] == 0:
        st.info("No live telemetry received. Register a laboratory computer and start its agent to see data here.")
    st.markdown("### Detection analytics")
    a, b = st.columns(2)
    with a: charts.pie({"Normal": k["normal_detections"], "Suspicious": k["suspicious_detections"]}, "Normal vs suspicious detections", {"Normal": "#22c55e", "Suspicious": "#ef4444"}, "ov1")
    with b: charts.bar(d["alerts_by_severity"], "Alerts by severity", charts.RISK, key="ov2")
    a, b = st.columns(2)
    ev = pd.DataFrame(d["events_by_day"])
    with a: charts.lines(ev.groupby("date", as_index=False)["count"].sum() if not ev.empty else ev, "date", "count", title="Activity trend (events per day)", key="ov3")
    with b: charts.bar(d["alert_categories"], "Top suspicious activity categories", horizontal=True, key="ov4")
    a, b = st.columns(2)
    al = pd.DataFrame(d["alerts_by_day"])
    with a: charts.lines(al.groupby("date", as_index=False)["count"].sum() if not al.empty else al, "date", "count", title="Alerts over time", key="ov5")
    with b: charts.pie(d["computer_status"], "Computer connection status", key="ov6")
    st.markdown("### Investigation queue")
    st.markdown("#### Recent alerts"); tables.show_table(d["recent_alerts"], ["alert_id", "created_at", "user_id", "computer_id", "category", "severity", "status"], "No alerts yet.")
    st.markdown("#### Recent activity"); tables.show_table(d["recent_events"], ["event_id", "timestamp", "user_id", "computer_id", "category", "description"], "No activity events received.")
    header.last_updated()


live(render)()
