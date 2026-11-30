import streamlit as st
from components.sidebar import setup_page, live
from components import tables, filters, header
from components.filters import filter_bar
from services import alert_service, api_client as api, auth_service
setup_page("Security alerts", "Investigate potential insider threat indicators. No automatic punitive action is ever taken.", "view_alerts")
with filter_bar():
    a, b, c = st.columns(3)
    sev = a.selectbox("Severity", filters.SEVERITIES, format_func=lambda v: v or "All"); stt = b.selectbox("Status", [""] + filters.ALERT_STATUSES, format_func=lambda v: v or "All"); q = c.text_input("Search")


def render():
    r = alert_service.list_alerts(severity=sev, status=stt, q=q, page=st.session_state.get("al_page", 1), page_size=25)
    if not r: return
    tables.show_table(r["items"], ["alert_id", "created_at", "user_id", "computer_id", "category", "severity", "risk_score", "status", "assigned_to"], "No alerts match. Alerts appear when the ML engine flags activity that requires investigation.")
    tables.pager(r["total"], 25, "al"); header.last_updated()


live(render)()
r = alert_service.list_alerts(severity=sev, status=stt, q=q, page=1, page_size=100)
if r and r["items"]:
    aid = st.selectbox("Alert details", [i["alert_id"] for i in r["items"]])
    d = alert_service.detail(aid)
    if d:
        al = d["alert"]; x, y, z, w = st.columns(4); x.metric("Severity", al["severity"]); y.metric("Status", al["status"]); z.metric("Risk score", "n/a" if al["risk_score"] is None else f'{al["risk_score"]:.2f}'); w.metric("Assigned", al.get("assigned_name") or "-")
        st.caption(al["description"])
        if d["prediction"]:
            st.markdown("**Detection reason / indicators**"); st.write(d["prediction"]["reason"])
            tables.show_table(d["prediction"].get("indicators") or [], ["label", "recent", "baseline", "note"], "No baseline indicators.")
        t1, t2, t3, t4 = st.tabs(["Related events", "Notes", "History", "Update"])
        with t1: tables.show_table(d["related_events"], ["timestamp", "computer_id", "category", "description"], "No related events in the window.")
        with t2: tables.show_table(d["notes"], ["created_at", "author", "note"], "No investigation notes yet.")
        with t3:
            tables.show_table(d["history"], ["timestamp", "actor", "action", "result", "meta"], "No history."); tables.show_table(d["assignments"], ["created_at", "assignee", "by"], "No assignments.")
        with t4:
            if auth_service.can("manage_alerts"):
                admins = api.try_get("/admins") or []
                with st.form("upd"):
                    new = st.selectbox("Investigation status", filters.ALERT_STATUSES, index=filters.ALERT_STATUSES.index(al["status"]))
                    who = st.selectbox("Assign to", [None] + [x["id"] for x in admins], format_func=lambda i: "(unchanged)" if i is None else next(x["full_name"] for x in admins if x["id"] == i))
                    reason = st.text_area("Resolution reason (required for Resolved / False Positive)", al.get("resolution_reason") or "")
                    note = st.text_area("Add investigation note")
                    if st.form_submit_button("Save", type="primary"):
                        try:
                            body = {"status": new, "resolution_reason": reason or None}
                            if who is not None: body["assigned_to"] = who
                            alert_service.update(aid, **body)
                            if note.strip(): alert_service.add_note(aid, note)
                            st.success("Saved and recorded in the audit log."); st.rerun()
                        except api.APIError as e: st.error(str(e))
            else: st.info("Your role has read-only access to alerts.")
