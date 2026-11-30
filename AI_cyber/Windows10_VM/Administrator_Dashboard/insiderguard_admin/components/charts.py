import pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st
RISK = {"HIGH": "#ef4444", "CRITICAL": "#b91c1c", "MEDIUM": "#f97316", "LOW": "#22c55e"}
LAYOUT = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#cbd5e1", margin=dict(l=10, r=10, t=40, b=10), height=300)


def show(fig, key=None):
    fig.update_layout(**LAYOUT); st.plotly_chart(fig, use_container_width=True, key=key)


def empty(msg="No data in this period."): st.markdown(f'<div class="ig-note">{msg}</div>', unsafe_allow_html=True)


def pie(d: dict, title, colors=None, key=None):
    if not d or not sum(d.values()): return empty(f"{title}: no data yet.")
    fig = px.pie(names=list(d), values=list(d.values()), hole=.55, title=title, color=list(d), color_discrete_map=colors or {})
    show(fig, key)


def bar(d: dict, title, colors=None, horizontal=False, key=None):
    if not d: return empty(f"{title}: no data yet.")
    df = pd.DataFrame({"k": list(d), "v": list(d.values())})
    fig = px.bar(df, y="k", x="v", orientation="h", title=title) if horizontal else px.bar(df, x="k", y="v", title=title, color="k", color_discrete_map=colors or {})
    fig.update_layout(showlegend=False); fig.update_traces(marker_color=None) if False else None; show(fig, key)


def lines(df: pd.DataFrame, x, y, color=None, title="", key=None):
    if df.empty: return empty(f"{title}: no data yet.")
    show(px.line(df, x=x, y=y, color=color, title=title, markers=True), key)
