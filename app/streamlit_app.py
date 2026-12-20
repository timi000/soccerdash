"""Soccer Story dashboard: entry point (run: streamlit run app/streamlit_app.py)."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # make soccer_story importable

st.set_page_config(page_title="Soccer Story", page_icon="⚽", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Barlow:wght@600;700;800&family=Inter:wght@400;500;600;700&display=swap');
    html, body, .stApp, [data-testid="stMarkdownContainer"], button, input, select, textarea {
        font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
    }
    .stApp { background: #f5f7fa; color: #0f172a; }
    /* ---------- Sidebar: deep navy broadcast style ---------- */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #00193f 0%, #0f1c2e 100%);
        border-right: 1px solid #0b2a55;
    }
    [data-testid="stSidebar"] * { color: #e2e8f0; }
    [data-testid="stSidebar"] [data-testid="stSidebarNav"] a,
    [data-testid="stSidebarNavLink"] {
        border-radius: 8px;
        border-left: 3px solid transparent;
        margin: 2px 6px;
        transition: background 0.15s ease, border-color 0.15s ease;
    }
    [data-testid="stSidebarNavLink"] span { color: #cbd5e1 !important; font-weight: 500; }
    [data-testid="stSidebarNavLink"]:hover { background: rgba(56, 189, 248, 0.10); }
    [data-testid="stSidebarNavLink"]:hover span { color: #ffffff !important; }
    [data-testid="stSidebarNavLink"][aria-current="page"] {
        background: rgba(37, 99, 235, 0.28);
        border-left: 3px solid #38bdf8;
    }
    [data-testid="stSidebarNavLink"][aria-current="page"] span { color: #ffffff !important; font-weight: 700; }
    [data-testid="stSidebar"] button svg, [data-testid="stSidebarCollapseButton"] svg { fill: #e2e8f0; color: #e2e8f0; }
    /* ---------- Headings ---------- */
    h1, h2, h3, h4 {
        font-family: 'Barlow', 'Inter', system-ui, sans-serif !important;
        color: #0f172a !important;
        letter-spacing: -0.01em;
    }
    h1 {
        font-weight: 800 !important;
        text-transform: uppercase;
        letter-spacing: 0.01em;
        padding-bottom: 0.3rem;
        border-bottom: 3px solid #1d4ed8;
        display: inline-block;
    }
    h2, h3 { font-weight: 700 !important; }
    [data-testid="stCaptionContainer"] { color: #475569; }
    /* ---------- Tabs (NBA / PL style underline bar) ---------- */
    [data-testid="stTabs"] [role="tablist"] {
        gap: 0.25rem;
        border-bottom: 1px solid #e2e8f0;
        background: #ffffff;
        border-radius: 10px 10px 0 0;
        padding: 0 0.4rem;
    }
    [data-testid="stTabs"] [role="tab"] {
        padding: 0.65rem 0.95rem;
        font-weight: 600;
        color: #475569;
        transition: color 0.15s ease, background 0.15s ease;
    }
    [data-testid="stTabs"] [role="tab"]:hover { color: #0f172a; background: #f1f5f9; }
    [data-testid="stTabs"] [role="tab"][aria-selected="true"] { color: #00193f; font-weight: 700; }
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] { background-color: #1d4ed8; height: 3px; }
    /* inner (nested) tabs: lighter, compact pills */
    [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"] { background: transparent; border-bottom: 1px dashed #cbd5e1; }
    [data-testid="stTabs"] [data-testid="stTabs"] [role="tab"] { padding: 0.4rem 0.7rem; font-size: 0.88rem; }
    /* ---------- KPI cards ---------- */
    [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #1a3151;
        border-radius: 10px;
        padding: 0.7rem 0.85rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
        min-height: 100%;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] > div,
    [data-testid="stMetricLabel"] p {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
        font-size: 0.76rem !important;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        font-weight: 600;
        color: #475569 !important;
        line-height: 1.25 !important;
    }
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] > div {
        color: #0f172a;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
        font-size: clamp(1.0rem, 1.45vw, 1.45rem) !important;
        line-height: 1.2 !important;
    }
    [data-testid="stMetricDelta"],
    [data-testid="stMetricDelta"] > div {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
        font-size: 0.82rem !important;
        font-variant-numeric: tabular-nums;
        line-height: 1.25 !important;
    }
    /* ---------- Tables ---------- */
    [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
        overflow: hidden;
        font-variant-numeric: tabular-nums;
    }
    /* ---------- Inputs, buttons, expanders ---------- */
    [data-baseweb="select"] > div, [data-baseweb="input"] > div, [data-testid="stNumberInput"] input {
        background: #ffffff;
        border-color: #cbd5e1 !important;
        border-radius: 8px;
    }
    [data-baseweb="select"] > div:focus-within, [data-baseweb="input"] > div:focus-within {
        border-color: #1a3151 !important;
        box-shadow: 0 0 0 2px rgba(26, 49, 81, 0.18);
    }
    [data-testid="stSidebar"] [data-baseweb="select"] > div { background: #0f2a4d; border-color: #1e3a5f !important; }
    .stButton > button, .stDownloadButton > button {
        background: #ffffff;
        color: #00193f;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.15s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover {
        border-color: #1a3151;
        background: #00193f;
        color: #ffffff;
    }
    div[data-testid="stExpander"] {
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        background: #ffffff;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    /* ---------- Images (club crests) ---------- */
    [data-testid="stImage"] img { filter: drop-shadow(0 2px 4px rgba(15, 23, 42, 0.15)); }
    </style>
    """,
    unsafe_allow_html=True,
)

pages = [
    st.Page("home.py", title="Overview", icon="⚽", default=True),
    st.Page("section_club.py", title="Club Profile", icon="🏟️", url_path="club"),
    st.Page("section_players.py", title="Players", icon="👟", url_path="players"),
    st.Page("section_league_table.py", title="League Table", icon="📅", url_path="league_table"),
    st.Page("section_ucl.py", title="UCL", icon="🏆", url_path="ucl"),
    st.Page("section_transfers.py", title="Transfer Spending", icon="💸", url_path="transfers"),
    st.Page("section_finances.py", title="Finances", icon="💶", url_path="finances"),
    st.Page("section_analytics.py", title="Analytics", icon="🎢", url_path="analytics"),
]
st.navigation(pages).run()
