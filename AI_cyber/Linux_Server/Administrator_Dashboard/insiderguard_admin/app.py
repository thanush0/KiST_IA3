"""InsiderGuard AI - entrypoint. Signed-out users only ever see the sign-in page; the dashboard is a separate set of pages."""
import streamlit as st
st.set_page_config(page_title="InsiderGuard AI", page_icon=":material/shield:", layout="wide", initial_sidebar_state="expanded")
from components.sidebar import load_css, render_sidebar
from components import navigation
from services import auth_service

load_css()
if auth_service.is_logged_in():
    entries = navigation.dashboard_pages()
    pg = st.navigation([p for _, p, _ in entries], position="hidden")
    render_sidebar(entries)
else:
    pg = st.navigation([navigation.login_page()], position="hidden")
pg.run()
