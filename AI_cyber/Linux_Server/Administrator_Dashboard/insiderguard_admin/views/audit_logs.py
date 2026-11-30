import streamlit as st
from components.sidebar import setup_page
from components import tables, filters
from components.filters import filter_bar
from services import api_client as api
setup_page("Audit logs", "Append-only record of administrator actions", "view_audit")
r0 = api.try_get("/audit-logs", page_size=1)
with filter_bar():
    a, b, c, d = st.columns(4)
    act = a.selectbox("Action", [""] + (r0["actions"] if r0 else []), format_func=lambda v: v or "All"); res = b.selectbox("Result", ["", "success", "failed", "rejected", "locked", "rate_limited"], format_func=lambda v: v or "All"); who = c.text_input("Administrator email")
    with d: s, e = filters.date_range("aud_dates", 30)
r = api.try_get("/audit-logs", action=act, result=res, actor=who, start=str(s), end=str(e), page=st.session_state.get("aud_page", 1), page_size=50)
if r:
    tables.show_table(r["items"], ["id", "timestamp", "administrator_id", "actor", "action", "target", "result", "meta", "source_ip"], "No audit records match.")
    tables.pager(r["total"], 50, "aud")
st.caption("Audit records are read-only; the API provides no edit or delete operations.")
