from html import escape
import streamlit as st

SEV_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
SEV_COLOR = {"CRITICAL": "#B4233C", "HIGH": "#E8590C", "MEDIUM": "#D9A400", "LOW": "#2F9E6B"}


def ledger_html(title, items):
    """items: (label, value[, tone]) where tone in ok|bad|warn|None. One bordered strip with dividers."""
    cells = ""
    for it in items:
        label, value, tone = (list(it) + [None])[:3]
        dot = f'<i class="ig-dot {tone}"></i>' if tone else ""
        cells += f'<div class="ig-ledger-cell"><div class="ig-ledger-label">{dot}{escape(str(label))}</div><div class="ig-ledger-value">{escape(str(value))}</div></div>'
    return f'<div class="ig-ledger"><div class="ig-ledger-title">{escape(title)}</div><div class="ig-ledger-cells">{cells}</div></div>'


def cards(items, per_row=5, title=""):
    """Back-compat entry point used by pages: renders the items as a ledger strip."""
    st.markdown(ledger_html(title or "Summary", items), unsafe_allow_html=True)


def posture(open_alerts, high_risk, by_severity):
    """The overview's lead element: open-alert count plus a proportional severity strip."""
    total = sum(by_severity.values())
    if total:
        segs = "".join(f'<span style="flex:{by_severity[s]};background:{SEV_COLOR[s]}" title="{s.title()}: {by_severity[s]}"></span>' for s in SEV_ORDER if by_severity.get(s))
        legend = "".join(f'<span><i style="background:{SEV_COLOR[s]}"></i>{s.title()} <b>{by_severity[s]}</b></span>' for s in SEV_ORDER if by_severity.get(s))
        strip = f'<div class="ig-strip">{segs}</div><div class="ig-strip-legend">{legend}</div>'
    else:
        strip = '<div class="ig-strip ig-strip-empty"></div><div class="ig-strip-legend"><span>No alerts were raised in this period.</span></div>'
    if high_risk:
        msg, cls = f"{high_risk} high-risk {'alert needs' if high_risk == 1 else 'alerts need'} review first", "hot"
    elif open_alerts:
        msg, cls = "No high-risk alerts are open", "calm"
    else:
        msg, cls = "Nothing waiting for investigation", "calm"
    st.markdown(
        f'<div class="ig-posture {cls}"><div class="ig-posture-main"><div class="ig-posture-num">{open_alerts}</div>'
        f'<div><div class="ig-posture-h">Open alerts</div><div class="ig-posture-msg">{msg}</div></div></div>'
        f'<div class="ig-posture-bar"><div class="ig-posture-cap">Alerts in this period, by severity ({total})</div>{strip}</div></div>',
        unsafe_allow_html=True)
