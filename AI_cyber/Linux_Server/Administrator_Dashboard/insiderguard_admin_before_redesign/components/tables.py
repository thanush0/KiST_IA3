import pandas as pd, streamlit as st

# value -> (background, text) used to tint status-like cells
_TONES = {
    "CRITICAL": ("#F6D5DB", "#8C1A2E"), "HIGH": ("#FCE0CF", "#A8420A"), "MEDIUM": ("#F8EBC2", "#7A5C00"), "LOW": ("#D6EEE2", "#1E6B47"),
    "NEW": ("#DCE7F5", "#24508F"), "ACKNOWLEDGED": ("#E7E0F5", "#58409A"), "INVESTIGATING": ("#FCE0CF", "#A8420A"),
    "RESOLVED": ("#D6EEE2", "#1E6B47"), "FALSE_POSITIVE": ("#E3E8EB", "#4A5A64"),
    "Online": ("#D6EEE2", "#1E6B47"), "Warning": ("#F8EBC2", "#7A5C00"), "Offline": ("#E3E8EB", "#4A5A64"),
    "Agent error": ("#F6D5DB", "#8C1A2E"), "Agent Error": ("#F6D5DB", "#8C1A2E"), "Disabled": ("#E3E8EB", "#4A5A64"), "Revoked": ("#F6D5DB", "#8C1A2E"),
    "ok": ("#D6EEE2", "#1E6B47"), "warning": ("#F8EBC2", "#7A5C00"), "error": ("#F6D5DB", "#8C1A2E"), "unknown": ("#E3E8EB", "#4A5A64"),
    "active": ("#D6EEE2", "#1E6B47"), "disabled": ("#E3E8EB", "#4A5A64"), "revoked": ("#F6D5DB", "#8C1A2E"),
    "success": ("#D6EEE2", "#1E6B47"), "failed": ("#F6D5DB", "#8C1A2E"), "rejected": ("#FCE0CF", "#A8420A"), "locked": ("#F6D5DB", "#8C1A2E"), "rate_limited": ("#F8EBC2", "#7A5C00"),
    "Normal Activity": ("#D6EEE2", "#1E6B47"), "Potential Insider Threat": ("#FCE0CF", "#A8420A"),
}
_TINT_COLS = {"severity", "risk_level", "status", "connection_status", "agent_health", "predicted_class", "result", "investigation_status", "processing_status"}


def _tint(v):
    t = _TONES.get(v) if isinstance(v, str) else None
    return f"background-color:{t[0]};color:{t[1]};font-weight:600" if t else ""


def _is_time_col(c):
    return c in ("timestamp", "trained_at") or c.endswith("_at") or c in ("last_heartbeat", "last_activity")


def to_df(items, cols=None):
    df = pd.DataFrame(items)
    if cols and not df.empty: df = df[[c for c in cols if c in df.columns]]
    for c in df.columns:  # ISO strings -> "2026-11-19 07:10" (display only)
        if _is_time_col(c) and (pd.api.types.is_string_dtype(df[c]) or df[c].dtype == object):
            parsed = pd.to_datetime(df[c], errors="coerce", utc=True, format="ISO8601")
            df[c] = parsed.dt.strftime("%Y-%m-%d %H:%M").where(parsed.notna(), df[c])
    return df


def show_table(items, cols=None, empty_msg="No records found.", key=None):
    df = to_df(items, cols)
    if df.empty: st.markdown(f'<div class="ig-empty">{empty_msg}</div>', unsafe_allow_html=True); return df
    tint = [c for c in df.columns if c in _TINT_COLS]
    shown = df
    if tint:
        try: shown = df.style.map(_tint, subset=tint)
        except Exception: shown = df
    st.dataframe(shown, width="stretch", hide_index=True, key=key)
    return df


def pager(total, page_size, key):
    pages = max(1, -(-total // page_size))
    c1, c2 = st.columns([1, 5], vertical_alignment="center")
    page = c1.number_input("Page", 1, pages, 1, key=f"{key}_page")
    c2.markdown(f'<div class="ig-updated" style="margin:0">{total:,} records · page {page} of {pages}</div>', unsafe_allow_html=True)
    return int(page)
