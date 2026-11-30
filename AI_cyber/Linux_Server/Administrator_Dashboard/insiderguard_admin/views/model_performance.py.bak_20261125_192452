import pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st
from components.sidebar import setup_page
from components import charts, tables
from services import api_client as api
setup_page("Model performance", "Metrics are read from stored evaluation results - nothing is invented.", "view_models")
if api.is_central():
    m = api.try_get("/models")
    if m:
        st.markdown(f'Active detection: **{m["active"]["name"]}** (v{m["active"]["version"]}) · ML model file {"loaded" if m["model_file_loaded"] else "**not loaded**"}')
        st.info("No model evaluation metrics are stored by the Central Server, so none are shown. If the active detection is 'Rules baseline' there is no machine-learning model and no accuracy/precision/recall to report.")
    st.stop()
m = api.try_get("/models"); r = api.try_get("/metrics")
if not (m and r): st.stop()
st.markdown(f'Active model: **{m["active"]["name"]}** (v{m["active"]["version"]}) · model file {"loaded" if m["model_file_loaded"] else "**not loaded**"}')
if not r["items"]: st.info("No evaluation results stored. Train with `python scripts/train_models.py --csv <labelled.csv> --activate-best`."); st.stop()
df = pd.DataFrame(r["items"]); ver = df["version"].iloc[0]; df = df[df["version"] == ver]
st.caption(f'Evaluation version {ver} · trained {df["trained_at"].iloc[0]} · dataset size {int(df["dataset_size"].iloc[0])}')
tables.show_table(df[["model_name", "accuracy", "precision", "recall", "f1", "train_time_s", "inference_time_ms", "is_active"]].round(4).to_dict("records"))
long = df.melt("model_name", ["accuracy", "precision", "recall", "f1"], "metric", "value")
a, b = st.columns(2)
with a: charts.show(px.bar(long, x="model_name", y="value", color="metric", barmode="group", title="Model comparison", color_discrete_sequence=charts.PALETTE), "mp1")
with b: charts.show(px.scatter(df, x="recall", y="precision", text="model_name", title="Precision vs recall", color_discrete_sequence=charts.PALETTE), "mp2")
st.markdown("#### Confusion matrices (hold-out set; rows = actual, columns = predicted)")
cols = st.columns(len(df))
for c, (_, row) in zip(cols, df.iterrows()):
    f = px.imshow(row["confusion_matrix"], text_auto=True, x=["Normal", "Threat"], y=["Normal", "Threat"], title=row["model_name"], color_continuous_scale=[[0,"#E8F3F1"],[1,"#12857A"]])
    f.update_layout(coloraxis_showscale=False); f.update_layout(title=None)
    with c: charts.show(f, f"cm_{row['model_name']}", row["model_name"], height=240)
sel = st.selectbox("Model details", df["model_name"])
row = df[df["model_name"] == sel].iloc[0]
t1, t2, t3, t4, t5 = st.tabs(["Classification report", "Cross-validation", "Feature importance", "Class distribution", "Robustness & limitations"])
with t1: st.dataframe(pd.DataFrame(row["classification_report"]).T.round(3))
with t2:
    cv = row["cv_scores"]; st.write(f'{cv["metric"]} per fold: {[round(x, 3) for x in cv["folds"]]} · mean {cv["mean"]:.3f} ± {cv["std"]:.3f}')
with t3:
    if row["feature_importance"]: charts.bar(row["feature_importance"], "Feature importance", horizontal=True, key="mp3")
    else: st.info("This model type does not expose feature importance.")
with t4: charts.pie(row["class_distribution"], "Dataset class distribution", key="mp4")
with t5:
    rb = row["robustness"]; st.write(f'{rb["test"]}: F1 clean {rb["f1_clean"]:.3f} → noisy {rb["f1_noisy"]:.3f} (drop {rb["f1_drop"]:.3f})'); st.warning(row["limitations"])
