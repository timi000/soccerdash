"""League table by matchday (Overall, Home, Away, 8-game Form) across all seasons."""
import pandas as pd
import streamlit as st
from utils import data_gap, load, page_header, sort_leagues, table_height

from soccer_story import matchday_tables as mdt

page_header(
    "📅 League table by matchday",
    "Inspect the Overall, Home, Away, and 8-game Form tables after any matchday in any season.",
)

matches = load("matches.csv")
leagues = sort_leagues(matches["league"].dropna().unique().tolist())

c1, c2, c3 = st.columns([1.2, 1.0, 1.2])
league = c1.selectbox(
    "League",
    leagues,
    index=0,
    key="tbm_league",
)
seasons = sorted(matches.loc[matches["league"] == league, "season"].dropna().unique().tolist(), reverse=True)
season = c2.selectbox("Season", seasons, index=0, key="tbm_season")


@st.cache_data
def _cached_tables(lg: str, s: str, md: int):
    return mdt.tables_at_matchday(matches, lg, s, md)


@st.cache_data
def _cached_form(lg: str, s: str, md: int, window: int = 8):
    return mdt.form_table_at_matchday(matches, lg, s, md, window=window)


@st.cache_data
def _cached_max_md(lg: str, s: str) -> int:
    return mdt.max_matchday(matches, lg, s)


max_md = _cached_max_md(league, season)
if max_md == 0:
    data_gap(f"No matches found for {league} {season}.")
    st.stop()

md_options = list(range(max_md, 0, -1))
matchday = c3.selectbox(
    "Matchday",
    options=md_options,
    index=0,
    format_func=lambda m: f"Matchday {m}",
    key=f"tbm_md_{league}_{season}",
    help="Uses each club's first N league matches of the season (matching Performance after matchday), so Home P + Away P = Overall P.",
)

overall, home, away = _cached_tables(league, season, matchday)
form8 = _cached_form(league, season, matchday, window=8)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Overall leader", overall.iloc[0]["team"], f"{int(overall.iloc[0]['pts'])} pts (GD {int(overall.iloc[0]['gd']):+d})")
k2.metric("Best home team", home.iloc[0]["team"], f"{int(home.iloc[0]['pts'])} pts in {int(home.iloc[0]['played'])} H")
k3.metric("Best away team", away.iloc[0]["team"], f"{int(away.iloc[0]['pts'])} pts in {int(away.iloc[0]['played'])} A")
k4.metric("Best 8-game form", form8.iloc[0]["team"], f"{int(form8.iloc[0]['pts'])} pts in last {int(form8.iloc[0]['played'])} games")


def _format_tbl(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={
        "position": "#", "team": "Club", "played": "P", "w": "W", "d": "D", "l": "L",
        "gf": "GF", "ga": "GA", "gd": "GD", "pts": "Pts", "ppg": "PPG", "form": "Form (oldest → latest)",
    })


tab_all, tab_home, tab_away, tab_form = st.tabs([
    "Overall table",
    "Home table",
    "Away table",
    "Form table (last 8)",
])
col_cfg = {
    "GD": st.column_config.NumberColumn(format="%+d"),
    "PPG": st.column_config.NumberColumn(format="%.2f"),
}

with tab_all:
    tbl = _format_tbl(overall)
    st.dataframe(tbl, hide_index=True, use_container_width=True, height=table_height(len(tbl)), column_config=col_cfg)
    st.download_button(
        "Download Overall table (CSV)",
        tbl.to_csv(index=False).encode(),
        f"table_overall_{league.replace(' ', '_')}_{season}_MD{matchday}.csv",
        "text/csv",
    )

with tab_home:
    tbl_h = _format_tbl(home)
    st.dataframe(tbl_h, hide_index=True, use_container_width=True, height=table_height(len(tbl_h)), column_config=col_cfg)
    st.download_button(
        "Download Home table (CSV)",
        tbl_h.to_csv(index=False).encode(),
        f"table_home_{league.replace(' ', '_')}_{season}_MD{matchday}.csv",
        "text/csv",
    )

with tab_away:
    tbl_a = _format_tbl(away)
    st.dataframe(tbl_a, hide_index=True, use_container_width=True, height=table_height(len(tbl_a)), column_config=col_cfg)
    st.download_button(
        "Download Away table (CSV)",
        tbl_a.to_csv(index=False).encode(),
        f"table_away_{league.replace(' ', '_')}_{season}_MD{matchday}.csv",
        "text/csv",
    )

with tab_form:
    st.caption(f"Each club's last (up to) 8 league matches played up to Matchday {matchday}, oldest → latest.")
    tbl_f = _format_tbl(form8)
    st.dataframe(tbl_f, hide_index=True, use_container_width=True, height=table_height(len(tbl_f)), column_config=col_cfg)
    st.download_button(
        "Download Form (last 8) table (CSV)",
        tbl_f.to_csv(index=False).encode(),
        f"table_form8_{league.replace(' ', '_')}_{season}_MD{matchday}.csv",
        "text/csv",
    )
