"""UCL & Domestic Cup Matches page: browse UEFA Champions League and Top-5 domestic cups."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from utils import PROCESSED, data_gap, load, load_json, page_header, table_height

from soccer_story import club_names, cups

page_header(
    "🏆 UCL & Cup Matches",
    "Browse completed results and upcoming fixtures across the UEFA Champions League and Europe's top-5 domestic cups.",
)

if not (PROCESSED / "cup_matches.csv").exists():
    data_gap("cup_matches.csv has not been built yet.")
    st.stop()

cup_df = load("cup_matches.csv")
crests = load_json("club_crests.json")

# Flat crest lookup across the European leagues for cup fixtures
_ALL_CRESTS: dict[str, str] = {}
for _lg_name, _lg_map in (crests or {}).items():
    if isinstance(_lg_map, dict) and _lg_name not in club_names.CALENDAR_YEAR_LEAGUES:
        for _team, _url in _lg_map.items():
            _ALL_CRESTS.setdefault(_team, _url)
_CREST_MATCHER = club_names.build_team_matcher(_ALL_CRESTS.keys()) if _ALL_CRESTS else None


def _lookup_crest(team: str) -> str | None:
    if not isinstance(team, str) or not team:
        return None
    if team in _ALL_CRESTS:
        return _ALL_CRESTS[team]
    if _CREST_MATCHER is not None:
        matched = _CREST_MATCHER(team)
        if matched:
            return _ALL_CRESTS.get(matched)
    return None


present_comps = set(cup_df["competition"].dropna().unique().tolist())
comp_options = [c for c in cups.COMPETITION_ORDER if c in present_comps] + sorted(
    present_comps - set(cups.COMPETITION_ORDER)
)
comp_options_with_all = comp_options + ["All competitions"]
season_options = sorted(cup_df["season"].dropna().unique().tolist(), reverse=True)
season_options_with_all = season_options + ["All seasons"]

f1, f2, f3, f4 = st.columns([1.4, 0.9, 0.9, 1.3])
sel_comp = f1.selectbox("Competition", comp_options_with_all, index=0, key="cup_comp")
sel_season = f2.selectbox("Season", season_options_with_all, index=0, key="cup_season")
sel_status = f3.selectbox("Status", ["All", "Completed", "Scheduled"], index=0, key="cup_status")
club_query = f4.text_input("Search club", value="", placeholder="e.g. Valencia, Arsenal…", key="cup_club_search").strip()

season_arg = None if sel_season == "All seasons" else sel_season
if sel_comp == "All competitions":
    filtered = cup_df.copy()
    if season_arg is not None:
        filtered = filtered[filtered["season"] == season_arg]
    filtered = filtered.sort_values(["date", "competition", "home", "away"], ascending=[False, True, True, True]).reset_index(drop=True)
else:
    filtered = cups.competition_matches(cup_df, sel_comp, season=season_arg)

if sel_status != "All":
    filtered = filtered[filtered["status"].str.lower() == sel_status.lower()]

if club_query:
    q = club_query.lower()
    filtered = filtered[
        filtered["home"].fillna("").str.lower().str.contains(q, regex=False)
        | filtered["away"].fillna("").str.lower().str.contains(q, regex=False)
    ]

filtered = filtered.reset_index(drop=True)

# Summary KPIs
completed = filtered[filtered["status"] == "completed"]
scheduled = filtered[filtered["status"] == "scheduled"]
avg_goals = (
    (completed["home_goals"].astype(float) + completed["away_goals"].astype(float)).mean()
    if not completed.empty
    else None
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Matches shown", f"{len(filtered):,}")
k2.metric("Completed", f"{len(completed):,}")
k3.metric("Scheduled", f"{len(scheduled):,}")
k4.metric("Goals / completed match", f"{avg_goals:.2f}" if avg_goals is not None and pd.notna(avg_goals) else "–")

if filtered.empty:
    st.info("No cup matches match the current filters.")
else:
    max_show = 200
    shown = filtered.head(max_show).copy()
    if len(filtered) > max_show:
        st.caption(f"Showing most recent {max_show} of {len(filtered):,} matches. Use the filters or club search to narrow down.")
    shown["Score"] = shown.apply(
        lambda r: f"{int(r['home_goals'])} – {int(r['away_goals'])}"
        if r["status"] == "completed" and pd.notna(r["home_goals"]) and pd.notna(r["away_goals"])
        else "vs",
        axis=1,
    )
    disp = pd.DataFrame({
        "Date": shown["date"],
        "Season": shown["season"],
        "Competition": shown["competition"],
        "Round": shown["round"],
        "Home Crest": [_lookup_crest(t) for t in shown["home"]],
        "Home": shown["home"],
        "Score": shown["Score"],
        "Away Crest": [_lookup_crest(t) for t in shown["away"]],
        "Away": shown["away"],
        "Status": shown["status"].str.capitalize(),
    })
    if sel_comp != "All competitions":
        disp = disp.drop(columns=["Competition"])
    st.dataframe(
        disp,
        hide_index=True,
        use_container_width=True,
        height=table_height(len(disp), max_rows=30),
        column_config={
            "Home Crest": st.column_config.ImageColumn("", width="small"),
            "Away Crest": st.column_config.ImageColumn("", width="small"),
        },
    )
    st.download_button(
        "Download filtered cup matches (CSV)",
        filtered.to_csv(index=False).encode(),
        f"cup_matches_{sel_comp.replace(' ', '_')}_{sel_season}.csv",
        "text/csv",
    )
    st.caption("Sources: UEFA public match feed & ESPN cup scoreboards (verified results & scheduled fixtures).")
