import streamlit as st
from components.sidebar import setup_page
from components import tables, metric_cards
from components.filters import filter_bar
from services import api_client as api, auth_service
setup_page("User management", "Anonymised laboratory user records (no personal data is stored)", "view_dashboard")
r0 = api.try_get("/users", page_size=1)
with filter_bar():
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search user ID")
    dept = c2.selectbox("Department", [""] + (r0["departments"] if r0 else []), format_func=lambda v: v or "All")
r = api.try_get("/users", q=q, department=dept, page=st.session_state.get("u_page", 1), page_size=25)
if r:
    tables.show_table(r["items"], ["user_id", "department", "role", "computer_id", "status", "last_activity", "registered_at"], "No users registered yet.")
    tables.pager(r["total"], 25, "u")
    if r["items"]:
        sel = st.selectbox("User", [i["user_id"] for i in r["items"]]); u = next(i for i in r["items"] if i["user_id"] == sel)
        if auth_service.can("view_activity"):
            act = api.try_get(f"/users/{sel}/activity", days=30)
            if act:
                metric_cards.cards([("Events (30d)", act["total_events"]), ("Categories", len(act["by_category"])), ("Detections on record", len(act["risk_history"]))], 3)
                st.markdown("**Risk history** (indicators only)"); tables.show_table(act["risk_history"], ["prediction_id", "timestamp", "predicted_class", "risk_score", "risk_level"], "No detections for this user.")
        if auth_service.can("manage_users"):
            with st.form("edit"):
                dep = st.text_input("Department", u["department"] or ""); rl = st.text_input("Role", u["role"] or "")
                stt = st.selectbox("Account status", ["active", "disabled"], index=0 if u["status"] == "active" else 1)
                if st.form_submit_button("Save changes"):
                    try: api.patch(f"/users/{sel}", {"department": dep, "role": rl, "status": stt}); st.success("Updated."); st.rerun()
                    except api.APIError as e: st.error(str(e))
if auth_service.can("manage_users"):
    with st.expander("Add user"):
        with st.form("add"):
            uid = st.text_input("Anonymised user ID"); dep = st.text_input("Department"); rl = st.text_input("Role"); comp = st.text_input("Assigned computer ID (optional)")
            if st.form_submit_button("Add user"):
                try: api.post("/users", {"user_id": uid, "department": dep or None, "role": rl or None, "computer_id": comp or None}); st.success("User added."); st.rerun()
                except api.APIError as e: st.error(str(e))
