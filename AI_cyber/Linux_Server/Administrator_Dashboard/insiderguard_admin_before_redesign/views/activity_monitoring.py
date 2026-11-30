import streamlit as st
from components.sidebar import setup_page, live
from components import tables, filters, header
from components.filters import filter_bar
from services import api_client as api
from backend.schemas import CATEGORIES
from services import central_adapter
if api.is_central(): CATEGORIES = [c.lower() for c in central_adapter.EVENT_TYPES]
setup_page("Activity monitoring", "Approved activity metadata from laboratory computers (no passwords, keystrokes or content)", "view_activity")
with filter_bar():
    a, b, c, d = st.columns(4)
    user = a.text_input("User ID"); comp = b.text_input("Computer ID"); cat = c.selectbox("Category", [""] + CATEGORIES, format_func=lambda v: v or "All"); q = d.text_input("Search")
    start, end = filters.date_range("act_dates")


def render():
    page = st.session_state.get("act_page", 1)
    r = api.try_get("/activity", user_id=user, computer_id=comp, category=cat, start=str(start), end=str(end), q=q, page=page, page_size=25)
    if not r: return
    df = tables.show_table(r["items"], ["event_id", "timestamp", "user_id", "computer_id", "category", "description", "source", "processing_status"], "No live telemetry received for these filters.")
    tables.pager(r["total"], 25, "act"); header.last_updated()
    if r["items"]:
        ev = st.selectbox("Event details", [i["event_id"] for i in r["items"]], key="act_sel")
        det = api.try_get(f"/activity/{ev}")
        if det: st.json(det)
    try:
        data, _ = api.download("/activity/export", method="GET", user_id=user, computer_id=comp, category=cat, start=str(start), end=str(end))
        st.download_button("Export filtered records (CSV)", data, "activity.csv", "text/csv")
    except api.APIError as e: st.caption(f"Export unavailable: {e}")


live(render)()
