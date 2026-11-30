import pandas as pd, streamlit as st


def to_df(items, cols=None):
    df = pd.DataFrame(items)
    if cols and not df.empty: df = df[[c for c in cols if c in df.columns]]
    return df


def show_table(items, cols=None, empty_msg="No records found.", key=None):
    df = to_df(items, cols)
    if df.empty: st.markdown(f'<div class="ig-note">{empty_msg}</div>', unsafe_allow_html=True); return df
    st.dataframe(df, use_container_width=True, hide_index=True, key=key); return df


def pager(total, page_size, key):
    pages = max(1, -(-total // page_size))
    c1, c2 = st.columns([1, 4])
    page = c1.number_input("Page", 1, pages, 1, key=f"{key}_page")
    c2.caption(f"{total} records · page {page} of {pages}")
    return int(page)
