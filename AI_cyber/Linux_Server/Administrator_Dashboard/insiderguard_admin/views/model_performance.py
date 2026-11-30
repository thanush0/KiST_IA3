import pandas as pd
import streamlit as st

from components.sidebar import setup_page
from services import api_client as api

setup_page(
    "Model performance",
    "Detection engine status, model availability and evaluation information.",
    "view_models",
)

m = api.try_get("/models")
if not m:
    st.error("Unable to retrieve model status from the Central Server.")
    st.stop()

active = m.get("active") or {}
name = active.get("name", "Unknown")
version = active.get("version", "Unknown")
loaded = bool(m.get("model_file_loaded", False))

st.subheader("Active detection system")

c1, c2, c3 = st.columns(3)
c1.metric("Active detection", name)
c2.metric("Version", str(version))
c3.metric("ML model file", "Loaded" if loaded else "Not loaded")

if loaded:
    st.success("A machine-learning model file is available to the detection service.")
else:
    st.info(
        "The system is currently using the Rules baseline. "
        "No machine-learning model file is loaded. "
        "Rule-based detection remains active."
    )

st.divider()
st.subheader("Detection mode")

if "rule" in str(name).lower() and not loaded:
    st.markdown("""
    **Rules-based detection is active.**

    - The Central Server evaluates incoming activity using configured rules.
    - Rule-based alerts and monitoring continue to work.
    - ML accuracy, precision, recall and F1 are not applicable to this
      rules-only configuration.
    """)
else:
    st.markdown(
        f"Current detection engine: **{name}**, version **{version}**."
    )

st.divider()
st.subheader("AI model integration")

st.info(
    "The AI model is available and its integration is in progress. "
    "The system currently uses Rules baseline for active detection."
)

st.markdown("**AI integration status**")

c1, c2, c3 = st.columns(3)

with c1:
    st.metric("AI model", "Available" if loaded else "Unavailable")

with c2:
    st.metric("AI integration", "In progress")

with c3:
    st.metric("Current detection", "Rules baseline")

st.markdown("""
**Current system status**

- Activity monitoring is active.
- Rule-based threat detection is active.
- Security alerts continue to work.
- AI-based detection is being prepared for future integration.
""")

with st.expander("About AI integration"):
    st.write(
        "InsiderGuard uses an AI model to support intelligent threat detection. "
        "The current system continues to monitor activity and identify "
        "suspicious behaviour using its active detection rules."
    )
