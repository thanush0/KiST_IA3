import streamlit as st
from components.sidebar import setup_page
from components import tables
from components.filters import filter_bar
from services import api_client as api, auth_service
from backend.detection import FEATURE_LABELS
setup_page("Threat detection", "ML detections. Scores are uncalibrated indicators, not probabilities of malicious intent.", "view_detections")
with filter_bar():
    a, b, c = st.columns(3)
    user = a.text_input("User ID"); risk = b.selectbox("Risk level", ["", "LOW", "MEDIUM", "HIGH"], format_func=lambda v: v or "All"); cls = c.selectbox("Class", ["", "Normal Activity", "Potential Insider Threat"], format_func=lambda v: v or "All")
r = api.try_get("/predictions", user_id=user, risk_level=risk, predicted_class=cls, page=st.session_state.get("pr_page", 1), page_size=25)
if r:
    tables.show_table(r["items"], ["prediction_id", "timestamp", "user_id", "computer_id", "predicted_class", "risk_score", "risk_level", "reason", "investigation_status"], "No detections yet. Run a detection once activity has been collected and a model is loaded.")
    tables.pager(r["total"], 25, "pr")
    if r["items"]:
        pid = st.selectbox("Prediction details", [i["prediction_id"] for i in r["items"]])
        p = api.try_get(f"/predictions/{pid}")
        if p:
            x, y, z = st.columns(3); x.metric("Class", p["predicted_class"]); y.metric("Risk level", p["risk_level"]); z.metric("Model score", "n/a" if p["risk_score"] is None else f'{p["risk_score"]:.2f}')
            st.caption(p["score_note"] + f' Model: {p["model_name"]} v{p["model_version"]}.')
            st.markdown("**Behavioural indicators** (recent window vs the user's own baseline - descriptive, not a model explanation)")
            tables.show_table(p.get("indicators") or [], ["label", "recent", "baseline", "note"], "No indicators exceeded the user's baseline (or no baseline period exists yet).")
            st.markdown("**Behavioural features**"); st.dataframe({FEATURE_LABELS.get(k, k): [v] for k, v in (p.get("features") or {}).items()}, hide_index=True)
            st.info(p["recommendation"])
if auth_service.can("run_detection"):
    with st.expander("Run detection for a user (uses the latest detection window)"):
        uid = st.text_input("User ID to analyse", key="run_uid")
        if st.button("Run detection") and uid:
            try:
                res = api.post(f"/detection/run/{uid}")
                st.success(f'{res["prediction"]["predicted_class"]} - risk {res["prediction"]["risk_level"]}' + (f' · alert {res["alert"]["alert_id"]} opened for investigation' if res["alert"] else ""))
            except api.APIError as e: st.error(str(e))
