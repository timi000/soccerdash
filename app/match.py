import pandas as pd
import streamlit as st
from utils import PROCESSED, calendar_season_note, data_gap, load, page_header, table_height, sort_leagues

from soccer_story import head_to_head as h2h
from soccer_story.european_h2h import (
    EUROPEAN_COMPETITIONS,
    all_h2h_clubs,
    combined_h2h_matches,
    h2h_summary_by_competition,
)

page_header("🆚 Head-to-Head", "Head-to-head record of two clubs: same-league detail, or any two clubs across the 9 leagues, domestic cups and UEFA competitions")

if not (PROCESSED / "matches.csv").exists():
    data_gap("data/processed/matches.csv is missing. Run python scripts/build_data.py.")
    st.stop()

matches = load("matches.csv")
european = load("european_matches.csv") if (PROCESSED / "european_matches.csv").exists() else pd.DataFrame()
cups = load("domestic_cup_h2h.csv") if (PROCESSED / "domestic_cup_h2h.csv").exists() else pd.DataFrame()


def _cup_coverage_note(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return ""
    parts = []
    for comp, sub in df.groupby("competition", sort=False):
        seasons = sorted(sub["season"].astype(str).unique())
        if comp == "Copa del Rey" and "2003-04" in seasons and "2006-07" in seasons:
            # ESPN only has the 2003-04 final; continuous coverage starts in 2006-07.
            parts.append("Copa del Rey 2006-07–" + seasons[-1] + " (plus the 2003-04 final)")
            continue
        span = seasons[0] if seasons[0] == seasons[-1] else f"{seasons[0]}–{seasons[-1]}"
        parts.append(f"{comp} {span}")
    return "**Domestic cup coverage (ESPN):** " + " · ".join(parts) + ". "


COVERAGE_NOTE = (
    "**European coverage:** UEFA Champions League / European Cup 1955–2027 · "
    "UEFA Europa League / UEFA Cup 1971–2027 (excluding the Inter-Cities Fairs Cup) · "
    "UEFA Conference League 2021–2027. Domestic league meetings come from matches.csv. "
    + _cup_coverage_note(cups)
    + "The Turkish Cup is not available from ESPN, so it is not included. "
    "A tie decided on penalties keeps its recorded score, so it counts as a draw on the scoreline."
)
DOMESTIC = "Domestic league"
DOMESTIC_CUPS = "Domestic cups"
CUP_COMPETITIONS = list(dict.fromkeys(cups["competition"].tolist())) if len(cups) else []
COMP_CHOICES = [DOMESTIC, *([DOMESTIC_CUPS] if len(cups) else []), *EUROPEAN_COMPETITIONS]

SAME_LEAGUE_VIEW = "Same league (detailed)"
ALL_CLUBS_VIEW = "All clubs (League, Cups & Europe)"
view = st.radio("View", [SAME_LEAGUE_VIEW, ALL_CLUBS_VIEW], horizontal=True, key="match_view",
                help="Same league keeps the detailed league-only breakdown. All clubs lets you pick any two clubs "
                     "from the 9 covered leagues, domestic cups or UEFA competitions, e.g. Real Madrid vs Bayern Munich.")


def _score(d: pd.DataFrame) -> pd.Series:
    return d["home_goals"].astype(int).astype(str) + " – " + d["away_goals"].astype(int).astype(str)


def _summary_display(summary: pd.DataFrame, club_a: str, club_b: str) -> pd.DataFrame:
    return summary.rename(columns={
        "competition": "Competition",
        "meetings": "Meetings",
        "club_a_wins": f"{club_a} wins",
        "draws": "Draws",
        "club_b_wins": f"{club_b} wins",
        "club_a_goals": f"{club_a} goals",
        "club_b_goals": f"{club_b} goals",
    })


def _history_display(h: pd.DataFrame) -> pd.DataFrame:
    out = h.copy()
    out["Date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out["Score"] = _score(out)
    out["Round"] = out["round"].fillna("").astype(str).replace("", "–")
    return out[["Date", "season", "competition", "Round", "home", "Score", "away"]].rename(
        columns={"season": "Season", "competition": "Competition", "home": "Home", "away": "Away"}
    )


def _kpis(summary: pd.DataFrame, club_a: str, club_b: str) -> None:
    total = summary.iloc[-1]
    k = st.columns(5)
    k[0].metric("Meetings", f"{int(total['meetings']):,}")
    k[1].metric(f"{club_a} wins", f"{int(total['club_a_wins']):,}", f"{int(total['club_a_goals']):,} goals", delta_color="off")
    k[2].metric("Draws", f"{int(total['draws']):,}")
    k[3].metric(f"{club_b} wins", f"{int(total['club_b_wins']):,}", f"{int(total['club_b_goals']):,} goals", delta_color="off")
    k[4].metric("Check", "adds up" if int(total["club_a_wins"]) + int(total["club_b_wins"]) + int(total["draws"]) == int(total["meetings"]) else "MISMATCH")


def _league_first_clubs() -> list[str]:
    """All H2H clubs with La Liga clubs first, then the other leagues in order, then European-only clubs."""
    ordered: list[str] = []
    seen: set[str] = set()
    for lg in sort_leagues(matches["league"].dropna().unique().tolist()):
        sub = matches[matches["league"] == lg]
        for c in sorted(set(sub["home"]) | set(sub["away"])):
            if c not in seen:
                ordered.append(c)
                seen.add(c)
    for c in all_h2h_clubs(matches, european):
        if c not in seen:
            ordered.append(c)
            seen.add(c)
    return ordered


if view == ALL_CLUBS_VIEW:
    st.caption(COVERAGE_NOTE)
    clubs_all = _league_first_clubs()

    c1, c2, c3 = st.columns([2, 2, 2])
    ia = clubs_all.index("Real Madrid") if "Real Madrid" in clubs_all else 0
    club_a = c1.selectbox("Team 1", clubs_all, index=ia, key="match_all_a")

    pair_any = pd.concat([
        matches[["home", "away"]],
        european[["home", "away"]] if len(european) else pd.DataFrame(columns=["home", "away"]),
        cups[["home", "away"]] if len(cups) else pd.DataFrame(columns=["home", "away"]),
    ], ignore_index=True)
    met = pair_any[(pair_any["home"] == club_a) | (pair_any["away"] == club_a)]
    met_counts = pd.concat([met["home"], met["away"]]).value_counts().drop(club_a, errors="ignore")
    only_met = c3.checkbox("Only clubs that have met", value=True, key="match_all_only_met",
                           help="Untick to list every club, including those that never played Team 1.")
    others = sorted(met_counts.index) if only_met else [c for c in clubs_all if c != club_a]
    if not others:
        data_gap(f"{club_a} has no opponents in this data.")
        st.stop()
    ib = others.index("Barcelona") if club_a == "Real Madrid" and "Barcelona" in others else 0
    club_b = c2.selectbox("Team 2", others, index=ib, key=f"match_all_b_{club_a}_{only_met}",
                          format_func=lambda c: f"{c} ({int(met_counts.get(c, 0))} meetings)")

    chosen = st.multiselect("Competitions", COMP_CHOICES, default=COMP_CHOICES, key="match_all_comps",
                            help="Domestic league covers every top-division league meeting between the two clubs. "
                                 "Domestic cups covers Copa del Rey, FA Cup, EFL Cup, Coppa Italia, DFB-Pokal, "
                                 "Coupe de France, Taça de Portugal, KNVB Beker and Copa do Brasil meetings.")

    st.subheader(f"{club_a} vs {club_b}")
    if not chosen:
        st.info("Select at least one competition.")
        st.stop()

    everything = combined_h2h_matches(matches, european, club_a, club_b, cup_matches_df=cups)
    if DOMESTIC in chosen:
        keep = [
            c for c in everything["competition"].unique()
            if c not in EUROPEAN_COMPETITIONS and c not in CUP_COMPETITIONS
        ]
    else:
        keep = []
    if DOMESTIC_CUPS in chosen:
        keep += [c for c in CUP_COMPETITIONS]
    keep += [c for c in chosen if c in EUROPEAN_COMPETITIONS]
    h = everything[everything["competition"].isin(keep)].reset_index(drop=True)

    if h.empty:
        if everything.empty:
            st.info(f"{club_a} and {club_b} have no recorded meetings in the domestic leagues, domestic cups or UEFA competitions in this data.")
        else:
            st.info(f"{club_a} and {club_b} have no meetings in the selected competitions "
                    f"({len(everything)} meeting{'s' if len(everything) != 1 else ''} in other competitions).")
        st.stop()

    summary = h2h_summary_by_competition(h, club_a, club_b)
    _kpis(summary, club_a, club_b)

    st.markdown("### Breakdown by Competition")
    summ_disp = _summary_display(summary, club_a, club_b)
    st.dataframe(summ_disp, hide_index=True, use_container_width=True, height=table_height(len(summ_disp)))

    st.markdown("### Match history")
    st.caption(f"{len(h)} meeting{'s' if len(h) != 1 else ''}, most recent first.")
    hist = _history_display(h)
    st.dataframe(hist, hide_index=True, use_container_width=True, height=table_height(len(hist)))
    st.stop()

st.caption("**Scope:** every match in this data is a top-division league match between two clubs of the same league "
           "(the engsoccerdata history is filtered to tier 1, football-data.co.uk covers the top flights only). "
           "No cups, no European games, no lower divisions, and no club appears in more than one league. "
           "Switch to *All clubs (League, Cups & Europe)* above to include domestic cup, UEFA Champions League, Europa League, and Conference League meetings. "
           "Calendar year is the year of the match date. European seasons run from August to May, so a season spans two years.")

DEFAULTS = {"league": "La Liga", "a": "Real Madrid", "b": "Barcelona"}
leagues = sort_leagues(matches.league.unique())
league = st.selectbox("League", leagues, key="match_league")
calendar_season_note(league)
lg = matches[matches.league == league]
clubs = sorted(set(lg.home) | set(lg.away))

c1, c2, c3 = st.columns([2, 2, 2])
ia = clubs.index(DEFAULTS["a"]) if league == DEFAULTS["league"] and DEFAULTS["a"] in clubs else 0
club_a = c1.selectbox("Team 1", clubs, index=ia, key=f"match_a_{league}")

met = lg[(lg.home == club_a) | (lg.away == club_a)]
met_counts = pd.concat([met.home, met.away]).value_counts().drop(club_a, errors="ignore")
only_met = c3.checkbox("Only clubs that have met", value=True, key="match_only_met",
                       help="Untick to also list clubs of this league that never played Team 1.")
others = sorted(met_counts.index) if only_met else [c for c in clubs if c != club_a]
if not others:
    data_gap(f"{club_a} has no league opponents in this data.")
    st.stop()
ib = others.index(DEFAULTS["b"]) if league == DEFAULTS["league"] and club_a == DEFAULTS["a"] and DEFAULTS["b"] in others else 0
club_b = c2.selectbox("Team 2", others, index=ib, key=f"match_b_{league}_{club_a}_{only_met}",
                      format_func=lambda c: f"{c} ({int(met_counts.get(c, 0))} meetings)")

f = h2h.fixture(matches, league, club_a, club_b)
st.subheader(f"{club_a} vs {club_b}")
if f.empty:
    data_gap(f"{club_a} and {club_b} have never met in the {league} in this data, so there is nothing to show.")
    st.stop()

with st.expander("How each stat is defined"):
    st.markdown(
        "- **Meetings** are all league matches between the two clubs, home or away, " + f"{f.date.min():%Y-%m-%d} to {f.date.max():%Y-%m-%d}" + ".\n"
        "- **Last away / home win**: the most recent meeting where that club was the away / home team and won.\n"
        "- **Biggest win**: largest goal margin for that club (either venue). If several matches share it, all are listed.\n"
        "- **Home / away wins**: meetings that club won at home / away. Home wins + away wins + the other club's wins + draws = meetings.\n"
        "- A dash or *None* means it never happened in this fixture.")

SHOW = {"date": "Date", "season": "Season", "year": "Year", "home": "Home", "score": "Score", "away": "Away"}


def table(d: pd.DataFrame, extra: dict | None = None):
    cols = {**SHOW, **(extra or {})}
    out = d[list(cols)].rename(columns=cols).copy()
    out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
    st.dataframe(out, hide_index=True, use_container_width=True, height=table_height(len(out)))


# 1. last result
st.markdown("### 1. Last result")
last = f.sort_values("date").tail(1).iloc[0]
res = "Draw" if last.winner == "Draw" else f"{last.winner} won"
st.markdown(f"**{last.home} {last.score} {last.away}** · {res} · {last.date:%d %b %Y} · season {last.season} · year {last.year}")

# record (items 7, 8 + draws, total)
rec = h2h.record(f, club_a, club_b)
st.markdown("### 7 & 8. Home and away wins (record)")
m = st.columns(5)
m[0].metric("Meetings", rec["meetings"])
m[1].metric("Draws", rec["draws"])
m[2].metric(f"{club_a} wins", rec[club_a]["wins"])
m[3].metric(f"{club_b} wins", rec[club_b]["wins"])
m[4].metric("Check", "adds up" if rec[club_a]["wins"] + rec[club_b]["wins"] + rec["draws"] == rec["meetings"] else "MISMATCH")
st.dataframe(pd.DataFrame({"Club": [club_a, club_b],
                           "Home wins": [rec[club_a]["home_wins"], rec[club_b]["home_wins"]],
                           "Away wins": [rec[club_a]["away_wins"], rec[club_b]["away_wins"]],
                           "Total wins": [rec[club_a]["wins"], rec[club_b]["wins"]]}),
             hide_index=True, use_container_width=True)


def per_club(title: str, fn, venue_col: bool = False):
    st.markdown(title)
    cols = st.columns(2)
    for col, club in zip(cols, (club_a, club_b)):
        with col:
            st.markdown(f"**{club}**")
            d = fn(club)
            if d.empty:
                st.write("None in this fixture.")
            else:
                table(d, {"venue": "Venue", "margin": "Margin"} if venue_col else None)


per_club("### 2. Last away win per club", lambda c: h2h.last_win(f, c, "away"))
per_club("### 3. Last home win per club", lambda c: h2h.last_win(f, c, "home"))
per_club("### 4. Biggest win per club (either venue)", lambda c: h2h.biggest_wins(f, c), venue_col=True)
per_club("### 5. Biggest home win per club", lambda c: h2h.biggest_wins(f, c, "home"), venue_col=True)
per_club("### 6. Biggest away win per club", lambda c: h2h.biggest_wins(f, c, "away"), venue_col=True)


n = min(10, len(f))
st.markdown("### 9. Results in the last 10 games")
st.caption(f"Showing the last {n} of {len(f)} meetings, most recent first." if len(f) >= 10
           else f"Only {len(f)} meeting{'s' if len(f) != 1 else ''} in this data, showing all, most recent first.")
l10 = h2h.last_n(f, 10).copy()
l10["result"] = l10.winner.map(lambda w: "Draw" if w == "Draw" else f"{w} won")
table(l10, {"result": "Result"})
