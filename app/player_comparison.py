"""Player Comparison page: side-by-side radar, per-90 bars, and full stat comparison."""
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
    "⚖️ Player Comparison",
    "Compare any two players across the covered leagues with percentile radar profiles, per-90 bars, and full season stats.",
)

if not (PROCESSED / "player_stats.csv").exists():
    st.warning("Player stats dataset not found. Run scripts/build_player_stats.py to build data/processed/player_stats.csv.")
    st.stop()

raw_df = load("player_stats.csv")
crests = load_json("club_crests.json")

seasons = pl.available_seasons(raw_df)
leagues = sort_leagues(raw_df["league"].dropna().unique().tolist())

qp_season = get_qp("pc_season")
season = st.selectbox(
    "Season",
    seasons,
    index=seasons.index(qp_season) if qp_season in seasons else 0,
    key="pc_season_sel",
)
season_df = pl.enrich_per_90(raw_df[raw_df["season"] == season].copy())

if season_df.empty:
    st.info(f"No player data available for {season}.")
    st.stop()


def _pick_index(options: list[str], preferred: list[str | None]) -> int:
    for item in preferred:
        if item and item in options:
            return options.index(item)
    return 0


def _club_players(lg: str, cl: str) -> pd.DataFrame:
    return (
        season_df[(season_df["league"] == lg) & (season_df["club"] == cl)]
        .sort_values(["goals_assists", "goals", "minutes", "player"], ascending=[False, False, False, True])
        .reset_index(drop=True)
    )


qp_la, qp_ca, qp_pa = get_qp("pc_la"), get_qp("pc_ca"), get_qp("pc_pa")
qp_lb, qp_cb, qp_pb = get_qp("pc_lb"), get_qp("pc_cb"), get_qp("pc_pb")

col_a, col_b = st.columns(2)

with col_a:
    st.markdown("#### Player A")
    a1, a2, a3 = st.columns([1.0, 1.1, 1.3])
    lg_a = a1.selectbox("League A", leagues, index=_pick_index(leagues, [qp_la, "La Liga"]), key="pc_lg_a")
    clubs_a = sorted(season_df[season_df["league"] == lg_a]["club"].unique().tolist())
    if "pc_club_a" in st.session_state and st.session_state["pc_club_a"] not in clubs_a:
        del st.session_state["pc_club_a"]
    club_a = a2.selectbox(
        "Club A",
        clubs_a,
        index=_pick_index(clubs_a, [qp_ca, "Valencia", "Real Madrid", "Arsenal", "Inter", "Bayern Munich", "Paris SG", "Benfica", "Ajax", "Galatasaray", "Flamengo"]),
        key="pc_club_a",
    )
    pl_df_a = _club_players(lg_a, club_a)
    names_a = pl_df_a["player"].tolist()
    if "pc_player_a" in st.session_state and st.session_state["pc_player_a"] not in names_a:
        del st.session_state["pc_player_a"]
    player_a_name = a3.selectbox("Player A", names_a, index=_pick_index(names_a, [qp_pa]), key="pc_player_a")
    row_a = pl_df_a[pl_df_a["player"] == player_a_name].iloc[0]

with col_b:
    st.markdown("#### Player B")
    b1, b2, b3 = st.columns([1.0, 1.1, 1.3])
    lg_b = b1.selectbox("League B", leagues, index=_pick_index(leagues, [qp_lb, "La Liga"]), key="pc_lg_b")
    clubs_b = sorted(season_df[season_df["league"] == lg_b]["club"].unique().tolist())
    if "pc_club_b" in st.session_state and st.session_state["pc_club_b"] not in clubs_b:
        del st.session_state["pc_club_b"]
    club_b = b2.selectbox(
        "Club B",
        clubs_b,
        index=_pick_index(clubs_b, [qp_cb, "Real Madrid", "Barcelona", "Man City", "Inter", "Bayern Munich", "Paris SG", "Porto", "PSV Eindhoven", "Fenerbahçe", "Palmeiras"]),
        key="pc_club_b",
    )
    pl_df_b = _club_players(lg_b, club_b)
    names_b = pl_df_b["player"].tolist()
    if "pc_player_b" in st.session_state and st.session_state["pc_player_b"] not in names_b:
        del st.session_state["pc_player_b"]
    player_b_name = b3.selectbox("Player B", names_b, index=_pick_index(names_b, [qp_pb]), key="pc_player_b")
    row_b = pl_df_b[pl_df_b["player"] == player_b_name].iloc[0]

set_qp(
    pc_season=season,
    pc_la=lg_a,
    pc_ca=club_a,
    pc_pa=player_a_name,
    pc_lb=lg_b,
    pc_cb=club_b,
    pc_pb=player_b_name,
)
calendar_season_note({lg_a, lg_b})

# --- Player Banner Cards ---
hdr_a, hdr_b = st.columns(2)
for col, row, lg_name, cl_name, accent in (
    (hdr_a, row_a, lg_a, club_a, "#1d4ed8"),
    (hdr_b, row_b, lg_b, club_b, "#e11d48"),
):
    with col:
        c_img, c_txt = st.columns([0.22, 0.78])
        crest_url = club_mod.club_crest_url(crests, lg_name, cl_name)
        if crest_url:
            c_img.image(crest_url, width=56)
        c_txt.markdown(
            f"<h3 style='margin:0;color:{accent};'>{row['player']}</h3>"
            f"<div style='color:#475569;font-size:0.9rem;'>{cl_name} · {lg_name} · {row['position']} · {season}</div>",
            unsafe_allow_html=True,
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Goals", int(row["goals"]))
        m2.metric("Assists", int(row["assists"]))
        m3.metric("G+A / 90", f"{row['ga_p90']:.2f}" if pd.notna(row["ga_p90"]) else "—")
        m4.metric("Minutes", f"{int(row['minutes']):,}")

cmp = pl.compare_players(raw_df, row_a, row_b, min_minutes=270)
radar_df = cmp["radar"]
table_df = cmp["table"]

# --- Radar + Per-90 Bar Charts ---
ch1, ch2 = st.columns(2)

with ch1:
    st.subheader(f"Percentile Radar (vs {cmp['pool_size']:,} players, ≥270 min)")
    if not radar_df.empty:
        labels = radar_df["label"].tolist()
        vals_a = radar_df["player_a_pct"].tolist()
        vals_b = radar_df["player_b_pct"].tolist()
        # Close the polygon
        labels_closed = labels + [labels[0]]
        vals_a_closed = vals_a + [vals_a[0]]
        vals_b_closed = vals_b + [vals_b[0]]

        fig_radar = go.Figure()
        fig_radar.add_trace(go.Scatterpolar(
            r=vals_a_closed,
            theta=labels_closed,
            fill="toself",
            name=f"{row_a['player']} ({club_a})",
            line=dict(color="#1d4ed8", width=2.5),
            fillcolor="rgba(29, 78, 216, 0.22)",
        ))
        fig_radar.add_trace(go.Scatterpolar(
            r=vals_b_closed,
            theta=labels_closed,
            fill="toself",
            name=f"{row_b['player']} ({club_b})",
            line=dict(color="#e11d48", width=2.5),
            fillcolor="rgba(225, 29, 72, 0.18)",
        ))
        fig_radar.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 100], ticksuffix="%", gridcolor="#e2e8f0"),
                angularaxis=dict(gridcolor="#e2e8f0"),
                bgcolor="#ffffff",
            ),
            height=400,
        )
        apply_editorial_style(fig_radar)
        st.plotly_chart(fig_radar, use_container_width=True)
    else:
        st.info("Insufficient per-90 data to render percentile radar.")

with ch2:
    st.subheader("Per-90 Output Comparison")
    if not radar_df.empty:
        fig_bar = go.Figure()
        fig_bar.add_trace(go.Bar(
            name=f"{row_a['player']} ({club_a})",
            x=radar_df["label"],
            y=radar_df["player_a_value"],
            marker_color="#1d4ed8",
            text=radar_df["player_a_value"].map(lambda v: f"{v:.2f}"),
            textposition="outside",
        ))
        fig_bar.add_trace(go.Bar(
            name=f"{row_b['player']} ({club_b})",
            x=radar_df["label"],
            y=radar_df["player_b_value"],
            marker_color="#e11d48",
            text=radar_df["player_b_value"].map(lambda v: f"{v:.2f}"),
            textposition="outside",
        ))
        fig_bar.update_layout(barmode="group", yaxis_title="Per 90 minutes", height=400)
        apply_editorial_style(fig_bar)
        st.plotly_chart(fig_bar, use_container_width=True)

# --- Full Stat Comparison Table ---
st.subheader("Full Season Stat Comparison")
display_tbl = table_df.rename(columns={
    "Player A": f"{row_a['player']} ({club_a})",
    "Player B": f"{row_b['player']} ({club_b})",
    "Delta": "A − B",
})
st.dataframe(display_tbl, use_container_width=True, hide_index=True, height=table_height(len(display_tbl)))
st.caption(
    f"Percentiles computed across all {cmp['pool_size']:,} players across {len(leagues)} leagues with ≥270 minutes in {season}. "
    "Source: ESPN public soccer API."
)
