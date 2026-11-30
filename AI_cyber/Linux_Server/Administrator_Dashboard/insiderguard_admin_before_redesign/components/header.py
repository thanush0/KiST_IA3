from datetime import datetime, timezone
from html import escape
import streamlit as st
from services import api_client as api


def page_header(title: str, description: str = "", section: str = ""):
    ok = st.session_state.get("server_ok", True)
    sec = f'<span class="ig-crumb">{escape(section)}</span>' if section else ""
    st.markdown(
        f'<div class="ig-pagehead"><div class="ig-pagehead-text">{sec}<h1>{escape(title)}</h1>'
        f'<p>{escape(description)}</p></div>'
        f'<div class="ig-pagehead-chips"><span class="ig-chip"><i class="ig-dot {"ok" if ok else "bad"}"></i>'
        f'{"Server connected" if ok else "Server unreachable"}</span>'
        f'<span class="ig-chip ig-chip-quiet">{datetime.now(timezone.utc):%H:%M} UTC</span></div></div>',
        unsafe_allow_html=True)


def last_updated():
    st.markdown(f'<div class="ig-updated">Last updated {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC</div>', unsafe_allow_html=True)
