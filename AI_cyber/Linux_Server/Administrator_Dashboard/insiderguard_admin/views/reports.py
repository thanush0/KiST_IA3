from datetime import date, timedelta
import streamlit as st
from components.sidebar import setup_page
from services import report_service, api_client as api
setup_page("Reports", "Generate and download security reports (access is audited)", "generate_reports")
t = report_service.types()
if not t: st.stop()
a, b = st.columns(2)
rt = a.selectbox("Report type", [x["id"] for x in t["types"]], format_func=lambda i: next(x["title"] for x in t["types"] if x["id"] == i))
fmt = b.selectbox("Format", t["formats"], index=t["formats"].index("pdf"))
c, d = st.columns(2); start = c.date_input("From", date.today() - timedelta(days=7)); end = d.date_input("To", date.today())
e, f = st.columns(2); uid = e.text_input("User ID (optional)"); cid = f.text_input("Computer ID (optional)")
if st.button("Generate report", type="primary"):
    try:
        data, mime = report_service.generate({"report_type": rt, "format": fmt, "start": str(start), "end": str(end), "user_id": uid or None, "computer_id": cid or None})
        st.session_state["report"] = (data, mime, f"{rt}.{fmt}"); st.success("Report ready.")
    except api.APIError as ex: st.error(str(ex))
if "report" in st.session_state:
    data, mime, name = st.session_state["report"]; st.download_button(f"Download {name}", data, name, mime)
st.caption("PDF tables show the first 40 rows; use CSV or JSON for complete data.")
