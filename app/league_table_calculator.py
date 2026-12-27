import pandas as pd
import streamlit as st
from utils import PROCESSED, calendar_season_note, data_gap, load, page_header, table_height, sort_leagues

from soccer_story import mini_table as mt

page_header("📊 Mini-table calculator",
            "Pick a league and one or more seasons, select clubs, and get a table from only the matches between them")

if not (PROCESSED / "matches.csv").exists():
    data_gap("data/processed/matches.csv is missing. Run python scripts/build_data.py.")
    st.stop()

matches = load("matches.csv")

c1, c2 = st.columns([1, 2])
leagues = sort_leagues(matches.league.unique())
league = c1.selectbox("League", leagues, key="ltc_league")
seasons_all = sorted(matches[matches.league == league].season.unique())  # oldest -> newest
mode = c2.radio("Seasons", ["Single season", "Season range", "Pick several seasons"], horizontal=True, key="ltc_mode",
                help="A range or a pick of several seasons builds ONE combined table over all of them.")
calendar_season_note(league)
if mode == "Single season":
    season = st.selectbox("Season", seasons_all[::-1], key="ltc_season")
    seasons = [season]
elif mode == "Season range":
    first, last = st.select_slider("From season to season (inclusive)", options=seasons_all,
                                   value=(seasons_all[-5] if len(seasons_all) > 5 else seasons_all[0], seasons_all[-1]),
                                   key=f"ltc_range_{league}")
    seasons = [x for x in seasons_all if first <= x <= last]
else:
    seasons = st.multiselect("Seasons", seasons_all[::-1], default=seasons_all[-2:][::-1], key=f"ltc_several_{league}",
                             placeholder="Choose one or more seasons")
    seasons = sorted(seasons)
if not seasons:
    st.info("Choose at least one season.", icon="👆")
    st.stop()
label = mt.season_label(seasons)

clubs = mt.teams_in(matches, league, seasons)
tkey = f"ltc_teams_{league}_{seasons[0]}_{seasons[-1]}_{len(seasons)}_{mode}"
teams = st.multiselect(f"Clubs ({len(clubs)} in the {league} {label})", clubs, key=tkey,
                       placeholder="Choose two or more clubs")
custom_name = st.text_input("Name your mini-league (optional)", key="ltc_name", max_chars=80,
                            placeholder="e.g. Big Four 2005-2009. Leave blank to use the league and seasons.")
b1, b2, _ = st.columns([1, 1, 6])
# Select-all / clear are callbacks so they can change the multiselect's state before it is drawn.
b1.button("Select all", key="ltc_all", on_click=lambda: st.session_state.__setitem__(tkey, clubs))
b2.button("Clear", key="ltc_clear", on_click=lambda: st.session_state.__setitem__(tkey, []))

with st.expander("How the table is built"):
    st.markdown(
        "- Only league matches of the chosen season(s) where **both** clubs are in your selection are counted. "
        "Every other match is ignored.\n"
        "- With several seasons, all those matches are added into **one** combined table (one league only). "
        "A club that was not in the league in some of the seasons is still listed; it only gets the matches that exist.\n"
        "- **Points:** 3 for a win, 1 for a draw, in every season. This is the dashboard's rule everywhere "
        "(the Performance after matchday page and the full-season tables do the same), so old 2-points-per-win "
        "seasons are recomputed with 3 to stay comparable.\n"
        "- **Order:** points, then goal difference, then goals scored. Clubs still level are listed alphabetically; "
        "there is no head-to-head tie-break.\n"
        "- An unfinished current season counts the matches played so far.\n"
        "- For a single season with all clubs selected the result is the full-season table from the match data."
    )

if len(teams) < 2:
    st.info("Select at least two clubs to build a table. Only matches between the selected clubs are counted.", icon="👆")
    st.stop()

table, counted = mt.calculate(matches, league, seasons, teams)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Clubs selected", len(teams))
k2.metric("Seasons", len(seasons))
k3.metric("Matches counted", len(counted))
k4.metric("Goals in those matches", int(counted.home_goals.sum() + counted.away_goals.sum()))
if len(counted) == 0:
    data_gap(f"The selected clubs have no league matches against each other in the {league} {label} data.")
    st.stop()
if len(seasons) == 1:
    expected = mt.possible_matches(len(teams))
    if len(counted) < expected:
        st.caption(f"{len(counted)} of {expected} possible fixtures (a full home-and-away set) are in the data for this selection "
                   "(the season may be unfinished, or the source is missing some games).")
else:
    with_matches = counted.season.nunique()
    st.caption(f"Matches were found in {with_matches} of the {len(seasons)} selected seasons"
               + (" (the others have no match between two selected clubs)." if with_matches < len(seasons) else "."))

title = custom_name.strip() or f"{league} {label}: mini-table"
st.subheader(title)
if custom_name.strip():
    st.caption(f"Built from {league} {label} matches between the selected clubs.")
st.dataframe(
    table.rename(columns={"position": "#", "team": "Club", "played": "P", "w": "W", "d": "D", "l": "L",
                          "gf": "GF", "ga": "GA", "gd": "GD", "pts": "Pts"}),
    hide_index=True, use_container_width=True, height=table_height(len(table)),
    column_config={"GD": st.column_config.NumberColumn(format="%+d")},
)

st.subheader(f"Matches counted ({len(counted)})")
shown = counted.assign(Date=counted.date.dt.strftime("%Y-%m-%d"),
                       Result=counted.home_goals.astype(str) + "–" + counted.away_goals.astype(str))
st.dataframe(shown[["season", "Date", "home", "Result", "away"]].rename(columns={"season": "Season", "home": "Home", "away": "Away"}),
             hide_index=True, use_container_width=True, height=table_height(len(shown), max_rows=20))
fname = (f"{title}.csv" if custom_name.strip() else f"mini_table_{league}_{seasons[0]}_{seasons[-1]}.csv").replace(" ", "_").replace("/", "-")
st.download_button("Download table (CSV)", table.to_csv(index=False).encode(), fname, "text/csv")
