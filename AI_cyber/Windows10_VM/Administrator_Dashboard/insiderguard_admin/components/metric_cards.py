import streamlit as st
def cards(items, per_row=5):
    for i in range(0, len(items), per_row):
        cols = st.columns(per_row)
        for c, (label, value) in zip(cols, items[i:i + per_row]): c.metric(label, value)
