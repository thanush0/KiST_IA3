from pathlib import Path
import streamlit as st
from services import api_client as api, auth_service

CSS = Path(__file__).resolve().parent.parent / "assets" / "styles.css"


def load_css(): st.markdown(f"<style>{CSS.read_text()}</style>", unsafe_allow_html=True)


def setup_page(title, description, permission=None):
    """Page bootstrap: config, CSS, auth gate, permission gate, sidebar, header. Backend enforces permissions too."""
    st.set_page_config(page_title=f"{title} - InsiderGuard AI", page_icon="🛡️", layout="wide")
    load_css()
    if not auth_service.is_logged_in():
        if st.session_state.get("session_expired"): st.warning("Your session expired. Please sign in again.")
        st.info("Please sign in to continue (open the main page).")
        try: st.page_link("app.py", label="Go to sign in", icon="🔐")
        except Exception: pass
        st.stop()
    if permission and not auth_service.can(permission):
        render_sidebar(); st.error("Your role does not have access to this page."); st.stop()
    render_sidebar()
    st.markdown(f"## {title}"); st.markdown(f'<div class="ig-sub">{description}</div>', unsafe_allow_html=True)


def render_sidebar():
    with st.sidebar:
        st.markdown('<div class="ig-brand">🛡️ InsiderGuard <span>AI</span></div>', unsafe_allow_html=True)
        u = st.session_state.get("user", {})
        st.caption(f"{u.get('full_name', '')} · {u.get('role', '')}")
        if api.is_central(): st.markdown('<span class="ig-pill ig-ok">Backend: Central Server</span>', unsafe_allow_html=True); st.caption(api._base())
        else: st.markdown('<span class="ig-pill ig-warn">STANDALONE local backend - not connected to the Central Server</span>', unsafe_allow_html=True)
        try:
            h = api.get("/health"); ok = h["status"] == "ok"
        except api.APIError: ok = False
        st.markdown(f'<span class="ig-pill {"ig-ok" if ok else "ig-bad"}">Server {"connected" if ok else "unreachable"}</span>', unsafe_allow_html=True)
        st.toggle("Auto-refresh", key="auto_refresh", help="Poll the backend periodically (interval set in System Configuration)")
        if st.button("Logout", use_container_width=True): auth_service.logout(); st.switch_page("app.py")


def live(fn):
    """Wrap a render function in a fragment that polls when auto-refresh is on."""
    interval = st.session_state.get("refresh_seconds", 30) if st.session_state.get("auto_refresh") else None
    return st.fragment(run_every=interval)(fn)
