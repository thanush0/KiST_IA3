import streamlit as st
from components.sidebar import setup_page
from components import tables
from components.filters import filter_bar
from services import computer_service, api_client as api, auth_service
setup_page("Lab computers", "Registered laboratory computers and monitoring agents", "view_dashboard")
with filter_bar():
    c1, c2 = st.columns([2, 1])
    q = c1.text_input("Search by computer ID or hostname"); status = c2.selectbox("Status", ["", "Online", "Offline", "Warning", "Agent Error", "Disabled", "Revoked"], format_func=lambda v: v or "All")
page = st.session_state.get("pc_page", 1)
r = computer_service.list_computers(q=q, status=status, page=page, page_size=25)
if r:
    tables.show_table(r["items"], ["computer_id", "hostname", "os", "ip_address", "agent_version", "connection_status", "agent_health", "monitoring_enabled", "last_heartbeat", "last_activity", "registered_at"],
                      "No computers registered. Use the form below to register a laboratory computer.")
    tables.pager(r["total"], 25, "pc")
    if r["items"]:
        st.markdown("### Computer details")
        sel = st.selectbox("Select computer", [i["computer_id"] for i in r["items"]])
        c = next(i for i in r["items"] if i["computer_id"] == sel)
        a, b, d = st.columns(3); a.metric("Status", c["connection_status"]); b.metric("Agent health", c["agent_health"]); d.metric("Last heartbeat", (c["last_heartbeat"] or "never").replace("T", " ")[:16])
        if auth_service.can("manage_computers"):
            x, y, z = st.columns(3)
            if x.button("Pause monitoring" if c["monitoring_enabled"] else "Resume monitoring"):
                try: computer_service.update(sel, monitoring_enabled=not c["monitoring_enabled"]); st.rerun()
                except api.APIError as e: st.error(str(e))
            if y.button("Disable agent", disabled=c["status"] != "active"):
                try: computer_service.update(sel, status="disabled"); st.rerun()
                except api.APIError as e: st.error(str(e))
            if z.button("Revoke agent key (permanent)", disabled=c["status"] == "revoked"):
                try: computer_service.update(sel, status="revoked"); st.rerun()
                except api.APIError as e: st.error(str(e))
        st.markdown("#### Activity history")
        h = api.try_get("/activity", computer_id=sel, page_size=50)
        if h: tables.show_table(h["items"], ["event_id", "timestamp", "user_id", "category", "description"], "No activity from this computer yet.")
if auth_service.can("manage_computers"):
    with st.expander("Register a computer"):
        with st.form("reg"):
            cid = st.text_input("Computer ID (letters, digits, - _ .)"); host = st.text_input("Hostname"); os_ = st.text_input("Operating system")
            ip = st.text_input("IP address (optional)")
            if st.form_submit_button("Register"):
                try:
                    res = computer_service.register({"computer_id": cid, "hostname": host, "os": os_ or None, "ip_address": ip or None})
                    st.success("Registered."); st.code(res["agent_api_key"]); st.warning(res["notice"])
                except api.APIError as e: st.error(str(e))
