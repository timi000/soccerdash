"""Soccer Story dashboard: entry point (run: streamlit run app/streamlit_app.py)."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # make soccer_story importable

st.set_page_config(page_title="Soccer Story", page_icon="⚽", layout="wide")
pages = [
    st.Page("home.py", title="Overview", icon="⚽", default=True),
    st.Page("ucl_money.py", title="UCL money", icon="🏆", url_path="ucl_money"),
    st.Page("ucl_predictions.py", title="UCL 2026-27 predictions", icon="🔮", url_path="ucl_predictions"),
    st.Page("points_after_matchday.py", title="Points after matchday N", icon="📈", url_path="points_after_matchday"),
    st.Page("transfers.py", title="Transfer spending", icon="💸", url_path="transfers"),
    st.Page("laliga_finances.py", title="La Liga finances", icon="💶", url_path="laliga_finances"),
    st.Page("tv_rights.py", title="TV rights over time", icon="📺", url_path="tv_rights"),
]
st.navigation(pages).run()
