"""Shared helpers for the Streamlit pages: paths, cached loaders, formatting."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
sys.path.insert(0, str(ROOT / "src"))  # make soccer_story importable on Streamlit Cloud


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(PROCESSED / name)


def eur_m(x: float) -> str:
    return "–" if pd.isna(x) else f"€{x / 1e6:,.1f}m"


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def data_gap(msg: str) -> None:
    st.warning(f"**Data gap:** {msg}", icon="⚠️")
