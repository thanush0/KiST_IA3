from html import escape
from pathlib import Path
import streamlit as st
from services import api_client as api, auth_service
from components import header, navigation

CSS = Path(__file__).resolve().parent.parent / "assets" / "styles.css"
GROUPS = ["Monitor", "Investigate", "Insight", "Administer"]

LOGO = ('<svg width="30" height="30" viewBox="0 0 32 32" fill="none"><path d="M16 2.5 4.5 7v8.2c0 7 4.8 12.4 11.5 14.3 6.7-1.9 11.5-7.3 11.5-14.3V7L16 2.5Z" fill="#12857A"/>'
        '<path d="M9 17.5c2.2 0 2.6-5 4.8-5s2 8 4.4 8 1.9-6 4.8-6" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<circle cx="23" cy="14.5" r="1.7" fill="#FF8A4C"/></svg>')


def load_css(): st.markdown(f"<style>{CSS.read_text()}</style>", unsafe_allow_html=True)


def setup_page(title, description, permission=None):
    """Page bootstrap: permission gate + page header. Backend enforces permissions too."""
    if not auth_service.is_logged_in(): st.stop()
    if permission and not auth_service.can(permission):
        header.page_header(title, "", navigation.section_of(title))
        st.error("Your role does not have access to this page."); st.stop()
    header.page_header(title, description, navigation.section_of(title))


def _initials(name):
    parts = [p for p in (name or "").replace("@", " ").replace(".", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def render_sidebar(entries):
    with st.sidebar:
        st.markdown(f'<div class="ig-brand">{LOGO}<div><div class="ig-brand-name">InsiderGuard</div><div class="ig-brand-sub">Administrator console</div></div></div>', unsafe_allow_html=True)
        for g in GROUPS:
            items = [p for grp, p, perm in entries if grp == g and auth_service.can(perm)]
            if not items: continue
            st.markdown(f'<div class="ig-navgroup">{g}</div>', unsafe_allow_html=True)
            for p in items: st.page_link(p)
        st.markdown('<div class="ig-navsep"></div>', unsafe_allow_html=True)
        try:
            h = api.get("/health"); ok = h["status"] == "ok"
        except api.APIError: ok = False
        if api.is_central():
            st.markdown(f'<div class="ig-sidestat"><i class="ig-dot {"ok" if ok else "bad"}"></i><span>Central Server</span></div><div class="ig-sidehint">{escape(api._base())}</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="ig-sidestat"><i class="ig-dot {"ok" if ok else "bad"}"></i><span>Standalone backend</span></div><div class="ig-sidehint">Not connected to the Central Server</div>', unsafe_allow_html=True)
        st.toggle("Live auto-refresh", key="auto_refresh", help="Poll the backend periodically (interval is set in System configuration)")
        u = st.session_state.get("user", {})
        st.markdown(f'<div class="ig-usercard"><div class="ig-avatar">{escape(_initials(u.get("full_name")))}</div><div><div class="ig-user-name">{escape(u.get("full_name", ""))}</div><div class="ig-user-role">{escape(u.get("role", ""))}</div></div></div>', unsafe_allow_html=True)
        if st.button("Sign out", width="stretch", icon=":material/logout:", key="signout"):
            auth_service.logout(); st.rerun()
    if "refresh_seconds" not in st.session_state:
        cfg = api.try_get("/system/config") if auth_service.can("view_config") else None
        if cfg: st.session_state["refresh_seconds"] = cfg["config"]["dashboard_refresh_seconds"]


def live(fn):
    """Wrap a render function in a fragment that polls when auto-refresh is on."""
    interval = st.session_state.get("refresh_seconds", 30) if st.session_state.get("auto_refresh") else None
    return st.fragment(run_every=interval)(fn)
