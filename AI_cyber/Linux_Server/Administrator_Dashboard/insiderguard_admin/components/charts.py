import pandas as pd, plotly.express as px, plotly.graph_objects as go, streamlit as st

TEAL, ORANGE, SLATE = "#12857A", "#E8590C", "#5B6F7B"
RISK = {"CRITICAL": "#B4233C", "HIGH": "#E8590C", "MEDIUM": "#D9A400", "LOW": "#2F9E6B"}
PALETTE = ["#12857A", "#3B6FB6", "#D9A400", "#E8590C", "#7A5BC4", "#5B6F7B", "#2F9E6B", "#B4233C"]
STATUS = {"Online": "#2F9E6B", "Warning": "#D9A400", "Offline": "#8A99A3", "Agent error": "#B4233C", "Agent Error": "#B4233C", "Disabled": "#5B6F7B", "Revoked": "#B4233C"}
FONT = "IBM Plex Sans, system-ui, sans-serif"
LAYOUT = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", colorway=PALETTE, height=290,
              font=dict(family=FONT, color="#3A4C57", size=12), margin=dict(l=4, r=4, t=8, b=4),
              hoverlabel=dict(bgcolor="#0E2A2F", font=dict(family=FONT, color="#fff", size=12), bordercolor="#0E2A2F"),
              legend=dict(orientation="h", y=-0.12, x=0, title=None), title=None)


def _axes(fig):
    fig.update_xaxes(showgrid=False, linecolor="#CBD4D9", ticks="outside", tickcolor="#CBD4D9", title=None)
    fig.update_yaxes(gridcolor="#DDE3E7", zeroline=False, showline=False, title=None)


def show(fig, key=None, title=None, height=None):
    """Draw a plotly figure inside a bordered card with the title as card heading."""
    t = title or (fig.layout.title.text if fig.layout.title and fig.layout.title.text else None)
    fig.update_layout(**LAYOUT)
    for d in fig.data:
        if isinstance(d, go.Scatter) and d.mode and "text" in d.mode: d.update(textposition="top center", marker=dict(size=10, color=TEAL))
    if height: fig.update_layout(height=height)
    if fig.data and not any(isinstance(d, (go.Pie, go.Heatmap)) for d in fig.data): _axes(fig)
    try: fig.update_layout(barcornerradius=4)
    except Exception: pass
    with st.container(border=True):
        if t: st.markdown(f'<div class="ig-card-title">{t}</div>', unsafe_allow_html=True)
        st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})


def empty(msg="No data in this period.", title=None):
    with st.container(border=True):
        if title: st.markdown(f'<div class="ig-card-title">{title}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="ig-empty">{msg}</div>', unsafe_allow_html=True)


def pie(d: dict, title, colors=None, key=None):
    if not d or not sum(d.values()): return empty("Nothing to show yet.", title)
    cmap = {**STATUS, **(colors or {})}
    names = list(d)
    fig = go.Figure(go.Pie(labels=names, values=[d[n] for n in names], hole=.66, sort=False, textinfo="none",
                           marker=dict(colors=[cmap.get(n, PALETTE[i % len(PALETTE)]) for i, n in enumerate(names)], line=dict(color="#fff", width=2)),
                           hovertemplate="%{label}: %{value} (%{percent})<extra></extra>"))
    fig.update_layout(annotations=[dict(text=f"<b style='font-size:24px;color:#1B2B34'>{sum(d.values()):,}</b>", showarrow=False, font=dict(size=12))])
    fig.update_layout(legend=dict(orientation="v", y=.5, x=1.0))
    show(fig, key, title)


def bar(d: dict, title, colors=None, horizontal=False, key=None):
    if not d: return empty("Nothing to show yet.", title)
    keys = [k for k in RISK if k in d] + [k for k in d if k not in RISK] if all(k in RISK for k in d) else list(d)
    df = pd.DataFrame({"k": keys, "v": [d[k] for k in keys]})
    cmap = colors or {}
    cols = [cmap.get(k, TEAL) for k in df["k"]]
    if horizontal:
        df = df.sort_values("v")
        fig = go.Figure(go.Bar(y=df["k"], x=df["v"], orientation="h", marker_color=TEAL, hovertemplate="%{y}: %{x}<extra></extra>"))
    else:
        fig = go.Figure(go.Bar(x=df["k"], y=df["v"], marker_color=cols, hovertemplate="%{x}: %{y}<extra></extra>"))
    fig.update_layout(showlegend=False)
    show(fig, key, title)


def lines(df: pd.DataFrame, x, y, color=None, title="", key=None):
    if df.empty: return empty("Nothing to show yet.", title)
    fig = px.line(df, x=x, y=y, color=color, markers=True, color_discrete_sequence=PALETTE)
    fig.update_traces(line=dict(width=2.4), marker=dict(size=6))
    if not color:
        fig.update_traces(line_color=TEAL, marker_color=TEAL, fill="tozeroy", fillcolor="rgba(18,133,122,.10)")
    show(fig, key, title)
