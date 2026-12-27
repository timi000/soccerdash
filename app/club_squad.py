"""Club Squad tab: club-level player stats, top contributors, and full squad table."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from utils import (
    PROCESSED,
    apply_editorial_style,
    calendar_season_note,
    get_qp,
    load,
    load_json,
    page_header,
    set_qp,
    sort_leagues,
    table_height,
)

from soccer_story import club as club_mod
from soccer_story import players as pl

page_header(
    "👥 Club Squad",
    "Top contributors, per-90 rates, and full squad statistics for any club in the covered leagues.",
)

if not (PROCESSED / "player_stats.csv").exists():
    st.warning("Player stats dataset not found. Run scripts/build_player_stats.py to build data/processed/player_stats.csv.")
    st.stop()

raw_df = load("player_stats.csv")
crests = load_json("club_crests.json")

leagues = sort_leagues(raw_df["league"].dropna().unique().tolist())
seasons = pl.available_seasons(raw_df)

qp_league = get_qp("league")
qp_club = get_qp("club")
qp_sq_season = get_qp("sq_season")

c1, c2, c3 = st.columns([1.2, 1.4, 1.0])
league = c1.selectbox(
    "League",
    leagues,
    index=leagues.index(qp_league) if qp_league in leagues else 0,
    key="squad_league",
)
season = c3.selectbox(
    "Season",
    seasons,
    index=seasons.index(qp_sq_season) if qp_sq_season in seasons else 0,
    key="squad_season",
)

club_options = sorted(raw_df[(raw_df["league"] == league) & (raw_df["season"] == season)]["club"].unique().tolist())
if not club_options:
    club_options = sorted(raw_df[raw_df["league"] == league]["club"].unique().tolist())

if "squad_club" in st.session_state and st.session_state["squad_club"] not in club_options:
    del st.session_state["squad_club"]

default_idx = 0
if qp_club and qp_club in club_options and (qp_league is None or qp_league == league):
    default_idx = club_options.index(qp_club)
else:
    for pref in ("Valencia", "Real Madrid", "Arsenal", "Inter", "Bayern Munich", "Paris SG",
                 "Benfica", "Ajax", "Galatasaray", "Flamengo"):
        if pref in club_options:
            default_idx = club_options.index(pref)
            break

club = c2.selectbox("Club", club_options, index=default_idx, key="squad_club")
set_qp(league=league, club=club, sq_season=season)
calendar_season_note(league)

squad = pl.club_squad_stats(raw_df, league=league, club=club, season=season)

if squad.empty:
    st.info(f"No squad player stats available for {club} in {season}.")
    st.stop()

# --- Club Crest + Header ---
h_img, h_txt = st.columns([0.1, 0.9])
crest_url = club_mod.club_crest_url(crests, league, club)
if crest_url:
    h_img.image(crest_url, width=60)
h_txt.markdown(
    f"<h2 style='margin:0;'>{club} — {season} Squad</h2>"
    f"<div style='color:#475569;'>{league} · {len(squad)} players with league appearances</div>",
    unsafe_allow_html=True,
)

# --- KPI Strip ---
top_scorer = squad.sort_values(["goals", "assists", "minutes"], ascending=[False, False, True]).iloc[0]
top_assister = squad.sort_values(["assists", "goals", "minutes"], ascending=[False, False, True]).iloc[0]
top_mins = squad.sort_values(["minutes", "games"], ascending=[False, False]).iloc[0]
total_goals = int(squad["goals"].sum())

k1, k2, k3, k4 = st.columns(4)
k1.metric("Top Scorer", top_scorer["player"], f"{int(top_scorer['goals'])} G · {int(top_scorer['assists'])} A")
kp_txt = f"{int(top_assister['key_passes'])} KP" if pd.notna(top_assister["key_passes"]) else "KP n/a"
k2.metric("Top Playmaker", top_assister["player"], f"{int(top_assister['assists'])} A · {kp_txt}")
k3.metric("Most Minutes", top_mins["player"], f"{int(top_mins['minutes']):,} min ({int(top_mins['games'])} apps)")
k4.metric("Squad League Goals", total_goals, f"{int(squad['assists'].sum())} assists")

# --- Top Contributors Horizontal Bar Chart ---
top_contrib = squad[squad["goals_assists"] > 0].head(10).copy()
if not top_contrib.empty:
    st.subheader("Top Attacking Contributors (Goals + Assists)")
    top_contrib = top_contrib.iloc[::-1]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=top_contrib["player"],
        x=top_contrib["goals"],
        name="Goals",
        orientation="h",
        marker_color="#1d4ed8",
        text=top_contrib["goals"],
        textposition="inside",
    ))
    fig.add_trace(go.Bar(
        y=top_contrib["player"],
        x=top_contrib["assists"],
        name="Assists",
        orientation="h",
        marker_color="#38bdf8",
        text=top_contrib["assists"],
        textposition="inside",
    ))
    fig.update_layout(barmode="stack", xaxis_title="Goals + Assists", height=max(280, 36 * len(top_contrib) + 80))
    apply_editorial_style(fig)
    st.plotly_chart(fig, use_container_width=True)

# --- Full Squad Table ---
st.subheader(f"Full Squad Statistics ({len(squad)} players)")
has_xg = "xg" in squad.columns and squad["xg"].notna().any()
cols = [
    "player",
    "position",
    "games",
    "starts",
    "minutes",
    "goals",
    "assists",
    "goals_assists",
    "goals_p90",
    "ga_p90",
    "shots",
    "key_passes",
    "yellow_cards",
    "red_cards",
]
if has_xg:
    cols.extend(["xg", "xa"])

tbl = squad[cols].copy()
for col in ("goals_p90", "ga_p90", "xg", "xa"):
    if col in tbl.columns:
        tbl[col] = tbl[col].round(2)

tbl = tbl.rename(columns={
    "player": "Player",
    "position": "Pos",
    "games": "Apps",
    "starts": "Starts",
    "minutes": "Min",
    "goals": "G",
    "assists": "A",
    "goals_assists": "G+A",
    "goals_p90": "G/90",
    "ga_p90": "G+A/90",
    "shots": "Shots",
    "key_passes": "KP",
    "yellow_cards": "YC",
    "red_cards": "RC",
    "xg": "xG",
    "xa": "xA",
})

st.dataframe(tbl, use_container_width=True, hide_index=True, height=table_height(len(tbl)))

st.download_button(
    f"Download {club} {season} squad CSV",
    data=squad.to_csv(index=False).encode("utf-8"),
    file_name=f"{club.lower().replace(' ', '_')}_{season}_squad.csv",
    mime="text/csv",
)
st.caption("Source: ESPN public soccer API (verified league appearances, minutes, goals, assists, shots, key passes, and cards).")
if squad["key_passes"].isna().all():
    st.caption(f"Key passes are not tracked by ESPN for {league} and are left blank.")
