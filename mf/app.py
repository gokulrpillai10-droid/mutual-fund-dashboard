"""Mutual Fund Performance Dashboard (Streamlit + Plotly + SQLite): the router.

Run:  streamlit run app.py
Each page lives in views/<page>.py with a render() function; shared SQL in data.py, the shared category in
state.py, chart builders in charts.py.
"""
from __future__ import annotations

import streamlit as st

import state
from data import DB
from ui import narrow_css, sidebar_autoclose_js, sidebar_nav_css
from views import drawdown, explorer, notes, overview, rolling, sip

FOOTER = "Source: AMFI via mfapi.in. Not investment advice."   # the caveats live in Data notes

PAGES = {"Overview": overview.render, "Rolling returns": rolling.render, "Drawdown": drawdown.render,
         "Scheme explorer": explorer.render, "SIP returns": sip.render, "Data notes": notes.render}

st.set_page_config(page_title="Mutual Fund Performance", layout="wide")
if not DB.exists():
    st.error("data/dash.db not found. Run: python3 src/build_dash_db.py out data/dash.db")
    st.stop()
state.persist_category()
st.sidebar.title("Mutual Fund Performance")
st.sidebar.markdown(sidebar_nav_css(), unsafe_allow_html=True)
st.sidebar.markdown(narrow_css(), unsafe_allow_html=True)
st.html(f"<script>{sidebar_autoclose_js()}</script>", unsafe_allow_javascript=True)
choice = st.sidebar.radio("Page", list(PAGES))
PAGES[choice]()
st.divider()
st.caption(FOOTER)
