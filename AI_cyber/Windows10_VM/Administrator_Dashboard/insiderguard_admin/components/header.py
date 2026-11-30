from datetime import datetime
import streamlit as st
def last_updated(): st.caption(f"Last updated: {datetime.utcnow():%Y-%m-%d %H:%M:%S} UTC")
