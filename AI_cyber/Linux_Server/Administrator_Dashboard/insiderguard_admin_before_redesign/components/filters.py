from datetime import date, timedelta
import streamlit as st
from backend.schemas import CATEGORIES

SEVERITIES = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW"]
ALERT_STATUSES = ["NEW", "ACKNOWLEDGED", "INVESTIGATING", "RESOLVED", "FALSE_POSITIVE"]


def filter_bar():
    """Bordered card that groups a page's filter widgets: `with filter_bar(): ...`"""
    return st.container(border=True)


def date_range(key, days=30):
    r = st.date_input("Date range", (date.today() - timedelta(days=days), date.today()), key=key)
    return (r[0], r[1]) if isinstance(r, tuple) and len(r) == 2 else (r, r) if not isinstance(r, tuple) else (r[0], r[0])
