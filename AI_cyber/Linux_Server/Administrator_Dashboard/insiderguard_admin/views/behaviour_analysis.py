import pandas as pd, plotly.graph_objects as go, streamlit as st
from components.sidebar import setup_page
from components import charts, tables
from services import api_client as api
from backend.detection import FEATURE_LABELS, FEATURES
setup_page("Behaviour analysis", "Recent activity versus each user's own baseline. Patterns are indicators, not statements about intent.", "view_behaviour")
if api.is_central():
    st.info("Behaviour baselines are NOT available in Central Server mode: the Central Server does not compute per-user windowed behavioural features. Activity counts per user are on the User Management page.")
    st.stop()
with st.container(border=True):
    a, b = st.columns([2, 1]); uid = a.text_input("User ID (anonymised)"); days = b.slider("History (days)", 8, 90, 30)
if not uid: st.info("Enter a user ID to analyse."); st.stop()
d = api.try_get(f"/users/{uid}/behaviour", days=days)
if not d: st.stop()
if not d["daily"]: st.warning("No activity events recorded for this user in the selected period."); st.stop()
df = pd.DataFrame(d["daily"]); rec, base = d["recent_7d_per_day"], d["baseline_per_day"]
st.markdown("#### Historical activity trend")
sel = st.multiselect("Metrics", FEATURES, default=["login_count", "file_access_count", "sensitive_access_count"], format_func=FEATURE_LABELS.get)
if sel: charts.lines(df.melt("date", sel, "metric", "value"), "date", "value", "metric", "Daily activity timeline", key="bh1")
st.markdown("#### Normal baseline vs recent activity (per day)")
if base:
    fig = go.Figure([go.Bar(name="Baseline", x=[FEATURE_LABELS[f] for f in FEATURES], y=[base[f] for f in FEATURES]), go.Bar(name="Recent 7 days", x=[FEATURE_LABELS[f] for f in FEATURES], y=[rec[f] for f in FEATURES])])
    fig.update_layout(barmode="group"); charts.show(fig, "bh2")
else: st.info("Not enough earlier history to build a baseline yet.")
c1, c2 = st.columns(2)
with c1: charts.pie(d["category_distribution"], "Activity category distribution", key="bh3")
with c2:
    lp = d["latest_prediction"]; st.markdown("**Unusual activity score (latest model result)**")
    st.metric("Model score", "No detection run" if not lp or lp["risk_score"] is None else f'{lp["risk_score"]:.2f}', help="Uncalibrated indicator, not a probability.")
st.markdown("#### Suspicious pattern indicators")
tables.show_table(d["indicators"], ["label", "recent", "baseline", "note"], "No indicators exceed this user's baseline.")
