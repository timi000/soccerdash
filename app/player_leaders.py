"""League Leaders page: top scorers, playmakers, and per-90 leaders across all covered leagues."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from utils import (
    PROCESSED,
    add_crest_and_link_columns,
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

from soccer_story import players as pl

page_header(
    "👟 League Leaders",
    "Top scorers, playmakers, and per-90 leaders across all covered leagues — filter by season, league, position, and minimum minutes.",
)

if not (PROCESSED / "player_stats.csv").exists():
    st.warning("Player stats dataset not found. Run scripts/build_player_stats.py to build data/processed/player_stats.csv.")
    st.stop()

raw_df = load("player_stats.csv")
crests = load_json("club_crests.json")

seasons = pl.available_seasons(raw_df)
leagues = sort_leagues(raw_df["league"].dropna().unique().tolist())
ALL_LEAGUES = f"All {len(leagues)} leagues"
league_options = [ALL_LEAGUES] + leagues
pos_options = ["All"] + [p for p in pl.POSITION_ORDER if p in set(raw_df["position"].dropna())]

has_xg = "xg" in raw_df.columns and raw_df["xg"].notna().any()
has_xa = "xa" in raw_df.columns and raw_df["xa"].notna().any()

METRIC_OPTIONS: dict[str, str] = {
    "Goals": "goals",
    "Assists": "assists",
    "Goals + Assists": "goals_assists",
    "Goals / 90": "goals_p90",
    "Assists / 90": "assists_p90",
    "G+A / 90": "ga_p90",
    "Non-Penalty Goals": "npg",
    "Shots": "shots",
    "Key Passes": "key_passes",
}
if has_xg:
    METRIC_OPTIONS["xG"] = "xg"
    METRIC_OPTIONS["Goals - xG"] = "g_minus_xg"
if has_xa:
    METRIC_OPTIONS["xA"] = "xa"

qp_season = get_qp("pl_season")
qp_league = get_qp("pl_league")
qp_pos = get_qp("pl_pos")
qp_metric = get_qp("pl_metric")

f1, f2, f3, f4, f5 = st.columns([0.9, 1.3, 0.9, 1.3, 1.2])
season = f1.selectbox(
    "Season",
    seasons,
    index=seasons.index(qp_season) if qp_season in seasons else 0,
    key="pl_season_sel",
)
league_choice = f2.selectbox(
    "League",
    league_options,
    index=league_options.index(qp_league) if qp_league in league_options else 0,
    key="pl_league_sel",
)
pos_choice = f3.selectbox(
    "Position",
    pos_options,
    index=pos_options.index(qp_pos) if qp_pos in pos_options else 0,
    key="pl_pos_sel",
)
metric_labels = list(METRIC_OPTIONS.keys())
metric_label = f4.selectbox(
    "Rank by",
    metric_labels,
    index=metric_labels.index(qp_metric) if qp_metric in metric_labels else 0,
    key="pl_metric_sel",
)
min_minutes = f5.slider("Min minutes", min_value=0, max_value=1200, value=270, step=90, key="pl_min_mins")

set_qp(
    pl_season=season,
    pl_league=league_choice if league_choice != ALL_LEAGUES else None,
    pl_pos=pos_choice if pos_choice != "All" else None,
    pl_metric=metric_label,
)

selected_leagues = None if league_choice == ALL_LEAGUES else [league_choice]
calendar_season_note(selected_leagues or leagues)
selected_pos = None if pos_choice == "All" else pos_choice
sort_col = METRIC_OPTIONS[metric_label]

pool = pl.league_leaders(
    raw_df,
    leagues=selected_leagues,
    season=season,
    position=selected_pos,
    min_minutes=min_minutes,
    sort_by=sort_col,
    top_n=10000,
)
leaders = pool.head(30).copy()

if leaders.empty:
    if sort_col == "key_passes":
        st.info("Key passes are not available for this selection.")
    else:
        st.info("No players match the selected filters. Try lowering the minimum minutes threshold.")
    st.stop()

# --- KPI Strip ---
top_scorer = pool.sort_values(["goals", "assists", "minutes"], ascending=[False, False, True]).iloc[0]
top_assister = pool.sort_values(["assists", "goals", "minutes"], ascending=[False, False, True]).iloc[0]
top_ga90 = pool.sort_values(["ga_p90", "goals_assists", "minutes"], ascending=[False, False, True]).iloc[0]

k1, k2, k3, k4 = st.columns(4)
k1.metric("Golden Boot Leader", f"{top_scorer['player']}", f"{int(top_scorer['goals'])} G ({top_scorer['club']})")
k2.metric("Top Playmaker", f"{top_assister['player']}", f"{int(top_assister['assists'])} A ({top_assister['club']})")
k3.metric("Best G+A / 90", f"{top_ga90['player']}", f"{top_ga90['ga_p90']:.2f} / 90 ({top_ga90['club']})")
k4.metric("Qualifying Players", f"{len(pool):,}", f"{season} · ≥{min_minutes} min")

# --- Editorial Scatter Chart ---
st.subheader("Goals vs Assists — Top Attacking Contributors" if not has_xg else "Goals vs xG — Finishing Efficiency")
chart_df = pool.sort_values(["goals_assists", "goals", "minutes"], ascending=[False, False, True]).head(60).copy()
top_labels = set(chart_df.head(12)["player"])
chart_df["label"] = chart_df["player"].where(chart_df["player"].isin(top_labels), "")

if has_xg and chart_df["xg"].notna().any():
    fig = px.scatter(
        chart_df,
        x="xg",
        y="goals",
        size="minutes",
        color="league",
        text="label",
        category_orders={"league": leagues},
        hover_data={"player": True, "club": True, "position": True, "goals": True, "xg": ":.2f", "assists": True, "minutes": True, "label": False},
        labels={"xg": "Expected Goals (xG)", "goals": "Goals", "league": "League"},
    )
else:
    fig = px.scatter(
        chart_df,
        x="assists",
        y="goals",
        size="minutes",
        color="league",
        text="label",
        category_orders={"league": leagues},
        hover_data={"player": True, "club": True, "position": True, "goals": True, "assists": True, "ga_p90": ":.2f", "key_passes": True, "minutes": True, "label": False},
        labels={"assists": "Assists", "goals": "Goals", "league": "League"},
    )

fig.update_traces(textposition="top center", textfont=dict(size=10, color="#0f172a"), marker=dict(opacity=0.85, line=dict(width=1, color="#ffffff")))
fig.update_layout(height=420)
apply_editorial_style(fig)
st.plotly_chart(fig, use_container_width=True)

# --- Ranked Table with inline crests + Club Profile links ---
st.subheader(f"Top {len(leaders)} — {metric_label} ({league_choice}, {season})")

display_cols = [
    "rank",
    "player",
    "club",
    "league",
    "position",
    "games",
    "minutes",
    "goals",
    "assists",
    "goals_assists",
    "goals_p90",
    "ga_p90",
    "shots",
    "key_passes",
]
if has_xg:
    display_cols.extend(["xg", "g_minus_xg"])
if has_xa:
    display_cols.append("xa")

tbl = leaders[display_cols].copy()
for col in ("goals_p90", "ga_p90", "xg", "g_minus_xg", "xa"):
    if col in tbl.columns:
        tbl[col] = tbl[col].round(2)

rename_map = {
    "rank": "#",
    "player": "Player",
    "club": "Club",
    "league": "League",
    "position": "Pos",
    "games": "Apps",
    "minutes": "Min",
    "goals": "G",
    "assists": "A",
    "goals_assists": "G+A",
    "goals_p90": "G/90",
    "ga_p90": "G+A/90",
    "shots": "Shots",
    "key_passes": "KP",
    "xg": "xG",
    "g_minus_xg": "G-xG",
    "xa": "xA",
}
tbl = tbl.rename(columns=rename_map)

tbl_aug, col_cfg = add_crest_and_link_columns(tbl, team_col="Club", league_col_or_val="League", crests=crests, include_link=True)
st.dataframe(
    tbl_aug,
    use_container_width=True,
    hide_index=True,
    height=table_height(len(tbl_aug)),
    column_config=col_cfg,
)

csv_bytes = leaders.to_csv(index=False).encode("utf-8")
st.download_button(
    "Download full qualifying leaderboard CSV",
    data=pool.to_csv(index=False).encode("utf-8"),
    file_name=f"player_leaders_{season}_{sort_col}.csv",
    mime="text/csv",
)

no_kp = sort_leagues(lg for lg, g in raw_df[raw_df["season"] == season].groupby("league") if g["key_passes"].isna().all())
if no_kp:
    st.caption(f"Key passes are not tracked by ESPN for {', '.join(no_kp)} and are left blank.")
if not has_xg:
    st.caption(
        f"Source: ESPN public soccer API (2025-26 & 2026-27 across {len(leagues)} leagues). "
        "Covers appearances, minutes, goals, assists, non-penalty goals, shots, shots on target, key passes (shot assists), and cards. "
        "xG/xA are not published by ESPN and are left blank rather than estimated."
    )
else:
    st.caption(f"Source: verified public player statistics across {len(leagues)} leagues.")
