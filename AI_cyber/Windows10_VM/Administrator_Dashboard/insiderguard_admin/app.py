import streamlit as st
st.set_page_config(page_title="InsiderGuard AI", page_icon="🛡️", layout="wide")
from components.sidebar import load_css, render_sidebar
from services import api_client as api, auth_service
load_css()

if auth_service.is_logged_in():
    render_sidebar()
    st.markdown('## 🛡️ InsiderGuard <span style="color:#22d3ee">AI</span> Administrator', unsafe_allow_html=True)
    st.markdown('<div class="ig-sub">Machine Learning-Based Insider Threat Detection for Research Laboratories</div>', unsafe_allow_html=True)
    st.success(f"Signed in as {st.session_state['user']['full_name']} ({st.session_state['user']['role']}). Use the sidebar to navigate.")
    st.markdown('<div class="ig-note">Risk scores are <b>indicators</b>, not proof of malicious intent. Every detection requires human investigation; the system never blocks or punishes users automatically.</div>', unsafe_allow_html=True)
    if "refresh_seconds" not in st.session_state:
        cfg = api.try_get("/system/config")
        if cfg: st.session_state["refresh_seconds"] = cfg["config"]["dashboard_refresh_seconds"]
    st.stop()

_, mid, _ = st.columns([1, 1.2, 1])
with mid:
    st.markdown('<div class="ig-brand" style="font-size:1.8rem;text-align:center;margin-top:3rem">🛡️ InsiderGuard <span>AI</span></div>', unsafe_allow_html=True)
    st.markdown('<div class="ig-sub" style="text-align:center">Administrator sign in</div>', unsafe_allow_html=True)
    if st.session_state.get("session_expired"): st.warning("Your session expired. Please sign in again.")
    with st.form("login"):
        email = st.text_input("Username" if api.is_central() else "Email"); pw = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", use_container_width=True, type="primary"):
            if not email or not pw: st.error("Enter your email and password.")
            else:
                try: auth_service.login(email, pw); st.rerun()
                except api.APIError as e: st.error(str(e))
    st.caption("Authorised personnel only. All sign-in attempts are recorded in the audit log.")
