"""This-season league table calculator: simulate remaining 2026-27 fixtures."""
import pandas as pd
import streamlit as st
from utils import PROCESSED, calendar_season_note, data_gap, load, page_header, table_height, sort_leagues

from soccer_story import season_calculator as sc

page_header(
    "🧮 League table predictor",
    "Start from the real standings so far this season, predict remaining fixtures, and see the projected final table.",
)

matches = load("matches.csv")
leagues = sort_leagues(matches["league"].dropna().unique().tolist())

c1, c2, c3 = st.columns([1.2, 1.0, 1.6])
league = c1.selectbox(
    "League",
    leagues,
    index=0,
    key="stc_league",
)
seasons = sorted(matches.loc[matches["league"] == league, "season"].dropna().unique().tolist(), reverse=True)
season = c2.selectbox("Season", seasons, index=0, key="stc_season")

sub = matches[(matches["league"] == league) & (matches["season"] == season)].copy()
if sub.empty:
    data_gap(f"No matches found for {league} {season}.")
    st.stop()

official_fx = load("fixtures_2026_27.csv") if (PROCESSED / "fixtures_2026_27.csv").exists() else None
scheduled, is_official, fx_source = sc.remaining_fixtures(matches, league, season, official_fixtures=official_fx)
unplayed = scheduled
actual_table = sc.build_table(sub, league=league)
teams = sorted(actual_table["team"].tolist())
latest_date = pd.to_datetime(sub["date"]).max().strftime("%Y-%m-%d")

project_ppg = c3.checkbox(
    "Project untouched remaining games by current PPG (estimate)",
    value=False,
    key="stc_ppg",
    help="When checked, any unplayed fixture you leave blank is projected using each club's current points-per-game pace.",
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Season", season, f"Data through {latest_date}")
k2.metric("Played matches", f"{len(sub)}")
k3.metric("Remaining unplayed pairings", f"{len(unplayed)}")
k4.metric("Current leader", actual_table.iloc[0]["team"], f"{int(actual_table.iloc[0]['pts'])} pts")
calendar_season_note(league)

if unplayed.empty:
    st.info(f"All double-round-robin fixtures for {league} {season} are already in the dataset. Showing the final standings.")
    st.dataframe(
        actual_table.rename(columns={
            "position": "#", "team": "Club", "played": "P", "w": "W", "d": "D", "l": "L",
            "gf": "GF", "ga": "GA", "gd": "GD", "pts": "Pts", "ppg": "PPG",
        }),
        hide_index=True,
        use_container_width=True,
        height=table_height(len(actual_table)),
        column_config={"GD": st.column_config.NumberColumn(format="%+d")},
    )
    st.stop()

if is_official:
    st.caption(
        f"Official **{season}** fixture calendar (source: `{fx_source}`). "
        "Already-played matches—including brought-forward fixtures—are excluded automatically."
    )
else:
    st.caption(
        "⚠️ Official future fixture dates are not available for this season. The remaining matchdays below are a "
        "**generated round-robin schedule** of every unplayed home-and-away pairing, not the official calendar."
    )
st.caption(f"**Tie-breaker for {league}:** {sc.tiebreak_rule(league)}.")

state_key = f"stc_preds_v2_{league}_{season}"
if state_key not in st.session_state:
    st.session_state[state_key] = scheduled.assign(home_goals=pd.NA, away_goals=pd.NA)

preds_all: pd.DataFrame = st.session_state[state_key]

st.subheader("1. Enter predicted scores for remaining fixtures")
f1, f2, f3 = st.columns([1.4, 1.4, 0.8])
md_list = sorted(preds_all["matchday"].unique().tolist())
md_opts = md_list + ["All remaining matchdays"]
md_pick = f1.selectbox(
    "Matchday",
    md_opts,
    index=0,
    format_func=lambda m: m if isinstance(m, str) else f"Matchday {m}",
    key=f"stc_md_{league}_{season}",
)
quick_fill = f2.selectbox(
    "Quick-fill visible fixtures",
    ["(none)", "Home win (2–0)", "Draw (1–1)", "Away win (0–2)", "Clear visible"],
    key=f"stc_qfill_{league}_{season}_{md_pick}",
)
if f3.button("Reset all picks", use_container_width=True, key=f"stc_reset_{league}_{season}"):
    st.session_state[state_key] = scheduled.assign(home_goals=pd.NA, away_goals=pd.NA)
    st.rerun()

if md_pick == "All remaining matchdays":
    visible_mask = pd.Series(True, index=preds_all.index)
else:
    visible_mask = preds_all["matchday"] == md_pick

if quick_fill != "(none)":
    fill_vals = {
        "Home win (2–0)": (2, 0),
        "Draw (1–1)": (1, 1),
        "Away win (0–2)": (0, 2),
        "Clear visible": (pd.NA, pd.NA),
    }[quick_fill]
    preds_all.loc[visible_mask, "home_goals"] = fill_vals[0]
    preds_all.loc[visible_mask, "away_goals"] = fill_vals[1]
    st.session_state[state_key] = preds_all

visible_df = preds_all.loc[visible_mask].copy()
visible_df["home_goals"] = pd.to_numeric(visible_df["home_goals"], errors="coerce")
visible_df["away_goals"] = pd.to_numeric(visible_df["away_goals"], errors="coerce")

edited = st.data_editor(
    visible_df,
    hide_index=True,
    use_container_width=True,
    height=table_height(len(visible_df), max_rows=12),
    key=f"stc_editor_{league}_{season}_{md_pick}",
    disabled=["matchday", "date", "home", "away"],
    column_config={
        "matchday": st.column_config.NumberColumn("MD"),
        "date": st.column_config.TextColumn("Date"),
        "home": st.column_config.TextColumn("Home"),
        "away": st.column_config.TextColumn("Away"),
        "home_goals": st.column_config.NumberColumn("Home G", min_value=0, max_value=15, step=1),
        "away_goals": st.column_config.NumberColumn("Away G", min_value=0, max_value=15, step=1),
    },
)

preds_all.loc[edited.index, ["home_goals", "away_goals"]] = edited[["home_goals", "away_goals"]]
st.session_state[state_key] = preds_all

n_entered = int((preds_all["home_goals"].notna() & preds_all["away_goals"].notna()).sum())

projected = sc.simulate_season_table(
    played_matches=sub,
    predicted_fixtures=preds_all,
    league=league,
    project_remaining_by_ppg=project_ppg,
)

st.subheader("2. Projected league table")
mode_note = (
    f"Includes **{n_entered}** predicted fixture(s)"
    + (
        f" + **PPG projection (estimate)** for the remaining {len(preds_all) - n_entered} fixture(s)."
        if project_ppg and (len(preds_all) - n_entered) > 0
        else "."
    )
)
st.caption(mode_note)

display_cols = [
    "position", "pos_change", "team", "zone", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "pts_gained", "ppg"
]
shown = projected[display_cols].rename(columns={
    "position": "#",
    "pos_change": "Δ Pos",
    "team": "Club",
    "zone": "Zone",
    "played": "P",
    "w": "W",
    "d": "D",
    "l": "L",
    "gf": "GF",
    "ga": "GA",
    "gd": "GD",
    "pts": "Pts",
    "pts_gained": "+Pts",
    "ppg": "PPG",
})

st.dataframe(
    shown,
    hide_index=True,
    use_container_width=True,
    height=table_height(len(shown)),
    column_config={
        "Δ Pos": st.column_config.NumberColumn(format="%+d"),
        "GD": st.column_config.NumberColumn(format="%+d"),
        "+Pts": st.column_config.NumberColumn(format="%+d"),
        "PPG": st.column_config.NumberColumn(format="%.2f"),
    },
)

st.download_button(
    "Download projected table (CSV)",
    shown.to_csv(index=False).encode(),
    f"projected_table_{league.replace(' ', '_')}_{season}.csv",
    "text/csv",
)
