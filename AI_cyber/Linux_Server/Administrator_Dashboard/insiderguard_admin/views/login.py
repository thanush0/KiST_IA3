"""Stand-alone sign-in page (shown whenever nobody is signed in)."""
import streamlit as st
from components.sidebar import load_css, LOGO
from services import api_client as api, auth_service

load_css()
st.markdown("<style>[data-testid=stSidebar],[data-testid=stSidebarCollapsedControl],[data-testid=stHeader]{display:none!important}.block-container{padding:0!important;max-width:100%!important}[data-testid=stMainBlockContainer]{padding:0!important}[data-testid=stHorizontalBlock]{gap:0!important}</style>", unsafe_allow_html=True)

BASELINE_SVG = """
<svg class="ig-lg-art" viewBox="0 0 520 215" fill="none" role="img" aria-label="Activity line rising above a person's normal range">
  <path d="M0 120 C60 112 90 126 140 118 S230 104 290 116 S400 120 520 112 L520 168 C440 176 400 170 330 176 S200 164 140 172 S50 168 0 176Z" fill="#3DD6C0" fill-opacity=".14"/>
  <path d="M0 148 C40 140 70 154 110 146 S170 138 210 148 S270 152 320 140 L360 138" stroke="#9FE9DE" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M360 138 L400 120 L430 52 L470 36" stroke="#FF8A4C" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="470" cy="36" r="6" fill="#FF8A4C"/><circle cx="470" cy="36" r="13" stroke="#FF8A4C" stroke-opacity=".4"/>
  <text x="40" y="198" fill="#9FC4C2" font-size="12" font-family="IBM Plex Sans, sans-serif">The person's own normal range</text>
  <text x="505" y="18" text-anchor="end" fill="#FFC3A3" font-size="12" font-family="IBM Plex Sans, sans-serif">Outside that range: a question to investigate</text>
</svg>"""

left, right = st.columns([1.12, 1], gap="small")
with left:
    with st.container(key="login_brand"):
        st.markdown(f"""
        <div class="ig-lg-brand">{LOGO}<span>InsiderGuard</span></div>
        <div class="ig-lg-body">
          <h2>Every alert starts as a question, not a verdict.</h2>
          <p>InsiderGuard compares activity on laboratory computers with each person's own baseline and raises indicators for a human to investigate. Nothing is blocked or punished automatically.</p>
          {BASELINE_SVG}
        </div>
        <div class="ig-lg-foot">Collected: activity metadata only. Never passwords, keystrokes, file contents or messages.</div>
        """, unsafe_allow_html=True)
with right:
    with st.container(key="login_form"):
        st.markdown('<div class="ig-lf-head"><h1>Sign in</h1><p>Administrator access to your laboratory workspace.</p></div>', unsafe_allow_html=True)
        if st.session_state.get("session_expired"):
            st.warning("Your session expired. Sign in again to continue.")
        with st.form("login", border=False):
            email = st.text_input("Username" if api.is_central() else "Email", placeholder="you@lab.org" if not api.is_central() else "Central Server username")
            pw = st.text_input("Password", type="password", placeholder="Your password")
            go = st.form_submit_button("Sign in", width="stretch", type="primary")
        if go:
            if not email or not pw:
                st.error("Enter your " + ("username" if api.is_central() else "email") + " and password.")
            else:
                try:
                    with st.spinner("Signing in"):
                        auth_service.login(email, pw)
                    st.rerun()
                except api.APIError as e:
                    st.error(str(e))
        st.markdown('<div class="ig-lf-foot">Authorised personnel only. Sign-in attempts are recorded in the audit log.</div>', unsafe_allow_html=True)
