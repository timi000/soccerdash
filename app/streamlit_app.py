"""Soccer Story dashboard: entry point (run: streamlit run app/streamlit_app.py)."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # make soccer_story importable

st.set_page_config(page_title="Soccer Story", page_icon="⚽", layout="wide")

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #f7f4ef 0%, #ffffff 220px);
    }
    [data-testid="stSidebar"] {
        background: #f3efe8;
        border-right: 1px solid #e4ddd2;
    }
    [data-testid="stSidebar"] [data-testid="stSidebarNav"] a {
        border-radius: 8px;
    }
    h1 {
        letter-spacing: -0.02em;
        padding-bottom: 0.25rem;
        border-bottom: 3px solid #c8102e;
        display: inline-block;
    }
    h2, h3 {
        color: #1f2933;
    }
    [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e6e0d6;
        border-radius: 12px;
        padding: 0.75rem 0.9rem;
        box-shadow: 0 1px 2px rgba(31, 41, 51, 0.05);
    }
    [data-testid="stMetricValue"] {
        color: #1f2933;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid #e6e0d6;
        border-radius: 10px;
        overflow: hidden;
    }
    div[data-testid="stExpander"] {
        border: 1px solid #e6e0d6;
        border-radius: 10px;
        background: #ffffff;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

pages = [
    st.Page("home.py", title="Overview", icon="⚽", default=True),
    st.Page("ucl_money.py", title="UCL money", icon="🏆", url_path="ucl_money"),
    st.Page("ucl_predictions.py", title="UCL 2026-27 predictions", icon="🔮", url_path="ucl_predictions"),
    st.Page("points_after_matchday.py", title="Performance after matchday", icon="📈", url_path="points_after_matchday"),
    st.Page("transfers.py", title="Transfer spending", icon="💸", url_path="transfers"),
    st.Page("laliga_finances.py", title="La Liga finances", icon="💶", url_path="laliga_finances"),
    st.Page("tv_rights.py", title="TV rights over time", icon="📺", url_path="tv_rights"),
    st.Page("match.py", title="Match", icon="🆚", url_path="match"),
    st.Page("goals_per_game.py", title="Goals per game", icon="⚽", url_path="goals_per_game"),
    st.Page("league_table_calculator.py", title="League table calculator", icon="🧮", url_path="league_table_calculator"),
]
st.navigation(pages).run()
