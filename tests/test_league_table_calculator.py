"""League table calculator: mini-table logic and page smoke tests."""
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from soccer_story import mini_table as mt  # noqa: E402

K1 = "ltc_teams_La Liga_2008-09_2008-09_1_Single season"
MATCHES = pd.read_csv(ROOT / "data" / "processed" / "matches.csv")
TABLES = pd.read_csv(ROOT / "data" / "processed" / "league_tables.csv")


def _toy():
    rows = [("A", "B", 2, 0, "2000-01-01"), ("B", "A", 1, 1, "2000-02-01"), ("A", "C", 5, 0, "2000-03-01"),
            ("B", "C", 1, 0, "2000-04-01"), ("C", "B", 3, 3, "2000-05-01"), ("D", "A", 9, 9, "2000-06-01")]
    d = pd.DataFrame(rows, columns=["home", "away", "home_goals", "away_goals", "date"])
    return d.assign(league="L", season="2000-01", source="s")


def test_toy_only_selected_pairs_count():
    t, c = mt.calculate(_toy(), "L", "2000-01", ["A", "B"])
    assert len(c) == 2  # A-C, B-C, C-B and D-A are ignored
    r = t.set_index("team")
    assert (r.loc["A", ["played", "w", "d", "l", "gf", "ga", "gd", "pts"]] == [2, 1, 1, 0, 3, 1, 2, 4]).all()
    assert (r.loc["B", ["played", "w", "d", "l", "gf", "ga", "gd", "pts"]] == [2, 0, 1, 1, 1, 3, -2, 1]).all()
    assert list(t.team) == ["A", "B"] and list(t.position) == [1, 2]


def test_toy_three_teams_and_tiebreak_goal_diff_then_goals():
    t, c = mt.calculate(_toy(), "L", "2000-01", ["A", "B", "C"])
    assert len(c) == 5
    r = t.set_index("team")
    assert r.pts.to_dict() == {"A": 7, "B": 5, "C": 1}
    assert list(t.team) == ["A", "B", "C"]
    # equal points: higher GD first, then higher GF, then name
    tied = pd.DataFrame([("X", "Y", 1, 0), ("Y", "Z", 1, 0), ("Z", "X", 1, 0)], columns=["home", "away", "home_goals", "away_goals"])
    assert list(mt.mini_table(tied, ["X", "Y", "Z"]).team) == ["X", "Y", "Z"]  # all level -> alphabetical


def test_team_without_matches_shows_zeros():
    t, c = mt.calculate(_toy(), "L", "2000-01", ["A", "Z"])
    assert c.empty and (t[["played", "pts"]] == 0).all().all()


def test_full_selection_matches_league_tables_csv():
    for league, season in [("La Liga", "2008-09"), ("Premier League", "2015-16"), ("Serie A", "1994-95"), ("Bundesliga", "1990-91")]:
        t, _ = mt.calculate(MATCHES, league, season, mt.teams_in(MATCHES, league, season))
        e = TABLES[(TABLES.league == league) & (TABLES.season == season)].set_index("team")
        t = t.set_index("team")
        cols = ["played", "w", "d", "l", "gf", "ga", "gd", "pts"]
        assert (t[cols].sort_index() == e[cols].sort_index()).all().all()
        assert t.pts.sum() == 3 * t.w.sum() + t.d.sum()
        assert t.w.sum() == t.l.sum() and t.gf.sum() == t.ga.sum()


def test_la_liga_2008_09_big_four_example():
    teams = ["Real Madrid", "Barcelona", "Atlético Madrid", "Valencia"]
    t, c = mt.calculate(MATCHES, "La Liga", "2008-09", teams)
    assert len(c) == mt.possible_matches(4) == 12 and (t.played == 6).all()


def test_page_runs_and_prompts_then_builds():
    at = AppTest.from_file(str(ROOT / "app" / "league_table_calculator.py"), default_timeout=60).run()
    assert not at.exception and any("at least two" in i.value for i in at.info)
    at.selectbox(key="ltc_league").select("La Liga").run()
    at.selectbox(key="ltc_season").select("2008-09").run()
    at.multiselect(key=K1).set_value(["Real Madrid", "Barcelona", "Valencia"]).run()
    assert not at.exception
    assert len(at.dataframe) == 2 and len(at.dataframe[1].value) == 6
    at.multiselect(key=K1).set_value(["Real Madrid"]).run()
    assert not at.exception and at.info and not at.dataframe


def test_custom_league_name_title():
    at = AppTest.from_file(str(ROOT / "app" / "league_table_calculator.py"), default_timeout=60).run()
    at.selectbox(key="ltc_league").select("La Liga").run()
    at.selectbox(key="ltc_season").select("2008-09").run()
    at.multiselect(key=K1).set_value(["Real Madrid", "Barcelona"]).run()
    assert "La Liga 2008-09: mini-table" in [x.value for x in at.subheader]  # blank -> default
    at.text_input(key="ltc_name").set_value("  El Clasico League ").run()
    assert not at.exception and "El Clasico League" in [x.value for x in at.subheader]


def _toy_multi():
    rows = [("A", "B", 2, 0, "2000-01-01", "2000-01"), ("B", "A", 1, 1, "2000-02-01", "2000-01"),
            ("A", "B", 0, 1, "2001-01-01", "2001-02"), ("B", "A", 3, 3, "2001-02-01", "2001-02"),
            ("A", "C", 4, 0, "2001-03-01", "2001-02"), ("C", "A", 0, 1, "2002-01-01", "2002-03"),
            ("B", "C", 1, 1, "2002-02-01", "2002-03"), ("A", "B", 9, 0, "2002-03-01", "2002-03")]
    d = pd.DataFrame(rows, columns=["home", "away", "home_goals", "away_goals", "date", "season"])
    return d.assign(league="L", source="s")


def test_multi_season_combines_and_matches_sum_of_seasons():
    m = _toy_multi()
    t, c = mt.calculate(m, "L", ["2000-01", "2001-02", "2002-03"], ["A", "B"])
    assert len(c) == 5 and set(c.season) == {"2000-01", "2001-02", "2002-03"}
    r = t.set_index("team")
    assert r.loc["A", ["played", "w", "d", "l", "gf", "ga", "pts"]].tolist() == [5, 2, 2, 1, 15, 5, 8]
    assert r.loc["B", ["played", "w", "d", "l", "gf", "ga", "pts"]].tolist() == [5, 1, 2, 2, 5, 15, 5]
    assert list(t.team) == ["A", "B"]
    total = sum(mt.calculate(m, "L", s, ["A", "B"])[0].set_index("team")[["played", "pts", "gf", "ga"]]
                for s in ["2000-01", "2001-02", "2002-03"])
    assert total.loc[t.team].equals(t.set_index("team")[["played", "pts", "gf", "ga"]])


def test_multi_season_club_missing_in_some_seasons_and_unselected_seasons_ignored():
    m = _toy_multi()
    assert mt.teams_in(m, "L", ["2000-01"]) == ["A", "B"]
    assert mt.teams_in(m, "L", ["2000-01", "2002-03"]) == ["A", "B", "C"]
    t, c = mt.calculate(m, "L", ["2001-02", "2002-03"], ["A", "C"])  # C only has matches in these seasons
    assert len(c) == 2 and t.set_index("team").loc["C", "played"] == 2
    t, c = mt.calculate(m, "L", "2000-01", ["A", "C"])  # a plain string still means one season
    assert c.empty and (t.played == 0).all()


def test_season_label():
    assert mt.season_label("2008-09") == "2008-09" and mt.season_label(["2008-09"]) == "2008-09"
    assert mt.season_label(["2007-08", "2005-06", "2006-07"]) == "2005-06 to 2007-08 (3 seasons)"


def test_la_liga_2005_09_example_and_incomplete_current_season():
    seasons = ["2005-06", "2006-07", "2007-08", "2008-09"]
    t, c = mt.calculate(MATCHES, "La Liga", seasons, ["Real Madrid", "Barcelona", "Sevilla", "Valencia"])
    r = t.set_index("team")
    assert len(c) == 48 and (r.played == 24).all()
    assert r.pts.to_dict() == {"Barcelona": 39, "Real Madrid": 36, "Sevilla": 35, "Valencia": 26}
    cur = sorted(MATCHES.season.unique())[-1]
    t2, c2 = mt.calculate(MATCHES, "Bundesliga", ["2024-25", cur], mt.teams_in(MATCHES, "Bundesliga", cur))
    assert (c2.season == cur).sum() == len(MATCHES[(MATCHES.league == "Bundesliga") & (MATCHES.season == cur)])  # partial season counted as is


def test_page_multi_season_range_and_several():
    at = AppTest.from_file(str(ROOT / "app" / "league_table_calculator.py"), default_timeout=60).run()
    at.selectbox(key="ltc_league").select("La Liga").run()
    at.radio(key="ltc_mode").set_value("Season range").run()
    at.select_slider(key="ltc_range_La Liga").set_range("2005-06", "2008-09").run()
    key = "ltc_teams_La Liga_2005-06_2008-09_4_Season range"
    at.multiselect(key=key).set_value(["Real Madrid", "Barcelona", "Sevilla", "Valencia"]).run()
    assert not at.exception
    assert "La Liga 2005-06 to 2008-09 (4 seasons): mini-table" in [x.value for x in at.subheader]
    assert len(at.dataframe[1].value) == 48 and "Season" in at.dataframe[1].value.columns
    at.text_input(key="ltc_name").set_value("Spanish big four").run()
    assert "Spanish big four" in [x.value for x in at.subheader]
    at.radio(key="ltc_mode").set_value("Pick several seasons").run()
    at.multiselect(key="ltc_several_La Liga").set_value(["2008-09", "2005-06"]).run()
    assert not at.exception
    at.multiselect(key="ltc_several_La Liga").set_value([]).run()
    assert not at.exception and any("at least one season" in i.value for i in at.info)
