"""Integrity tests for the historic European matches dataset and H2H helpers."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.european_h2h import (  # noqa: E402
    EUROPEAN_COMPETITIONS,
    H2H_COLUMNS,
    all_h2h_clubs,
    combined_h2h_matches,
    h2h_summary_by_competition,
)

PROCESSED = ROOT / "data" / "processed"
UCL = "UEFA Champions League"
UEL = "UEFA Europa League"
UECL = "UEFA Conference League"


@pytest.fixture(scope="module")
def european() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "european_matches.csv")


@pytest.fixture(scope="module")
def league() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "matches.csv")


@pytest.fixture(scope="module")
def cups() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "domestic_cup_h2h.csv")


def meetings(df: pd.DataFrame, a: str, b: str, competition: str | None = None) -> pd.DataFrame:
    mask = ((df["home"] == a) & (df["away"] == b)) | ((df["home"] == b) & (df["away"] == a))
    if competition is not None:
        mask &= df["competition"] == competition
    return df[mask]


def test_columns(european: pd.DataFrame) -> None:
    assert list(european.columns) == [
        "competition", "season", "date", "round", "home", "away",
        "home_goals", "away_goals", "source",
    ]


def test_competitions_and_coverage(european: pd.DataFrame) -> None:
    assert set(european["competition"]) == {UCL, UEL, UECL}
    spans = european.groupby("competition")["season"].agg(["min", "max", "count"])
    assert spans.loc[UCL, "min"] == "1955-56"
    assert spans.loc[UEL, "min"] == "1971-72"
    assert spans.loc[UECL, "min"] == "2021-22"
    for comp in (UCL, UEL, UECL):
        assert spans.loc[comp, "max"] == "2026-27"
    # Completed-match counts per modern season should be close to the full schedule.
    counts = european.groupby(["competition", "season"]).size()
    assert counts[(UCL, "2024-25")] >= 270
    assert counts[(UEL, "2018-19")] >= 500
    assert counts[(UECL, "2021-22")] >= 410
    assert counts[(UEL, "1971-72")] >= 120
    assert counts[(UCL, "1955-56")] >= 25


def test_no_duplicate_matches(european: pd.DataFrame) -> None:
    assert not european.duplicated(["competition", "date", "home", "away"]).any()
    pair = european.apply(lambda r: "|".join(sorted([r["home"], r["away"]])), axis=1)
    tmp = european.assign(_pair=pair)
    assert not tmp.duplicated(["competition", "date", "_pair"]).any()


def test_goals_are_non_negative_integers(european: pd.DataFrame) -> None:
    for col in ("home_goals", "away_goals"):
        vals = european[col]
        assert vals.notna().all()
        assert pd.api.types.is_integer_dtype(vals)
        assert (vals >= 0).all()
        assert (vals <= 20).all()


def test_dates_and_seasons(european: pd.DataFrame) -> None:
    dates = pd.to_datetime(european["date"], format="%Y-%m-%d")
    assert dates.notna().all()
    assert european["season"].str.match(r"^\d{4}-\d{2}$").all()
    start = european["season"].str[:4].astype(int)
    # A European season runs from June of the start year to June of the next year.
    season_start = pd.to_datetime(start.astype(str) + "-06-01")
    season_end = pd.to_datetime((start + 1).astype(str) + "-08-31")
    assert ((dates >= season_start) & (dates <= season_end)).all()
    assert (european["home"] != european["away"]).all()
    assert european["home"].notna().all() and european["away"].notna().all()
    assert european["source"].notna().all()


def test_no_placeholder_clubs(european: pd.DataFrame) -> None:
    names = pd.concat([european["home"], european["away"]])
    assert not names.str.contains(r"Winner|Loser|No\. \d|TBD", regex=True).any()


def test_official_awarded_results(european: pd.DataFrame) -> None:
    def score(date: str, home: str, away: str) -> tuple[int, int]:
        row = european[(european["date"] == date) & (european["home"] == home) & (european["away"] == away)]
        assert len(row) == 1, (date, home, away, len(row))
        return int(row["home_goals"].iloc[0]), int(row["away_goals"].iloc[0])

    assert score("2014-08-06", "Celtic", "Legia Warsaw") == (3, 0)
    assert score("2005-04-12", "Inter", "Milan") == (0, 3)
    assert score("2011-08-18", "Celtic", "Sion") == (3, 0)
    assert score("2011-08-25", "Sion", "Celtic") == (0, 3)
    assert score("2010-07-15", "Baku", "Budućnost Podgorica") == (0, 3)


def test_real_madrid_bayern_champions_league(european: pd.DataFrame, league: pd.DataFrame) -> None:
    h2h = combined_h2h_matches(league, european, "Real Madrid", "Bayern Munich", competitions=[UCL])
    assert len(h2h) >= 24
    assert set(h2h["competition"]) == {UCL}
    # 2011-12 semi-final second leg went to extra time: Bayern won 2-1.
    leg = h2h[h2h["date"] == "2012-04-25"]
    assert len(leg) == 1
    assert (int(leg["home_goals"].iloc[0]), int(leg["away_goals"].iloc[0])) == (2, 1)


def test_sevilla_europa_league(european: pd.DataFrame) -> None:
    sev = european[(european["competition"] == UEL) & ((european["home"] == "Sevilla") | (european["away"] == "Sevilla"))]
    assert len(sev) >= 80
    # Sevilla won the 2006, 2007, 2014, 2015, 2016, 2020 and 2023 finals.
    finals = sev[sev["round"] == "Final"]
    assert len(finals) >= 6
    won = 0
    for r in finals.itertuples(index=False):
        if r.home == "Sevilla" and r.home_goals > r.away_goals:
            won += 1
        if r.away == "Sevilla" and r.away_goals > r.home_goals:
            won += 1
    assert won >= 4


def test_valencia_european_history(european: pd.DataFrame) -> None:
    val = european[(european["home"] == "Valencia") | (european["away"] == "Valencia")]
    assert (val["competition"] == UCL).sum() >= 50
    assert (val["competition"] == UEL).sum() >= 50
    # 2000 and 2001 Champions League finals: Valencia lost both.
    for date in ("2000-05-24", "2001-05-23"):
        row = val[(val["date"] == date) & (val["round"] == "Final")]
        assert len(row) == 1


def test_combined_h2h_includes_league_and_europe(european: pd.DataFrame, league: pd.DataFrame) -> None:
    h2h = combined_h2h_matches(league, european, "Real Madrid", "Barcelona")
    assert list(h2h.columns) == H2H_COLUMNS
    assert (h2h["competition"] == "La Liga").sum() > 100
    assert h2h["competition"].isin(EUROPEAN_COMPETITIONS).sum() >= 4
    dates = pd.to_datetime(h2h["date"])
    assert dates.is_monotonic_decreasing
    assert set(h2h["winner"]) <= {"Real Madrid", "Barcelona", "Draw"}
    only_league = combined_h2h_matches(
        league, european, "Real Madrid", "Barcelona", competitions=["La Liga"]
    )
    assert set(only_league["competition"]) == {"La Liga"}


def test_summary_by_competition(european: pd.DataFrame, league: pd.DataFrame) -> None:
    h2h = combined_h2h_matches(league, european, "Sevilla", "Valencia")
    summary = h2h_summary_by_competition(h2h, "Sevilla", "Valencia")
    assert summary["competition"].iloc[-1] == "All competitions"
    total = summary.iloc[-1]
    parts = summary.iloc[:-1]
    assert total["meetings"] == len(h2h) == parts["meetings"].sum()
    for col in ("club_a_wins", "draws", "club_b_wins", "club_a_goals", "club_b_goals"):
        assert total[col] == parts[col].sum()
    assert total["club_a_wins"] + total["draws"] + total["club_b_wins"] == total["meetings"]
    assert (h2h["competition"] == UEL).sum() >= 1 or (h2h["competition"] == UCL).sum() >= 1


def test_summary_empty() -> None:
    empty = pd.DataFrame(columns=H2H_COLUMNS)
    summary = h2h_summary_by_competition(empty, "A", "B")
    assert len(summary) == 1
    assert summary["meetings"].iloc[0] == 0


def test_all_h2h_clubs(european: pd.DataFrame, league: pd.DataFrame) -> None:
    clubs = all_h2h_clubs(league, european)
    assert clubs == sorted(clubs)
    assert len(clubs) == len(set(clubs))
    for club in ("Valencia", "Celtic", "Rangers", "Dinamo Kyiv", "Ajax", "Porto"):
        assert club in clubs
    league_only = all_h2h_clubs(league, None)
    assert "Celtic" not in league_only
    assert set(league_only) <= set(clubs)


def test_cross_country_h2h_without_league_meetings(european: pd.DataFrame, league: pd.DataFrame) -> None:
    h2h = combined_h2h_matches(league, european, "Celtic", "Ajax")
    assert len(h2h) >= 2
    assert set(h2h["competition"]) <= set(EUROPEAN_COMPETITIONS)


# ---------------------------------------------------------------------------
# Streamlit AppTest smoke checks: Head-to-Head (app/match.py) and Club Comparison
# ---------------------------------------------------------------------------
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = ROOT / "app"
ALL_CLUBS_VIEW = "All clubs (League, Cups & Europe)"
ALL_COMPS = ["Domestic league", "Domestic cups", UCL, UEL, UECL]


def _tables(at) -> list[pd.DataFrame]:
    return [d.value for d in at.dataframe]


def _metrics(at) -> dict[str, str]:
    return {m.label: m.value for m in at.metric}


def test_match_page_default_keeps_same_league_view() -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    assert not at.exception, at.exception
    assert at.radio(key="match_view").value == "Same league (detailed)"
    assert [s.value for s in at.selectbox] == ["La Liga", "Real Madrid", "Barcelona"]
    assert at.selectbox(key="match_league").options[0] == "La Liga"
    heads = " ".join(x.value for x in at.markdown)
    assert "1. Last result" in heads and "9. Results in the last 10 games" in heads


def test_match_page_all_clubs_default_pair_includes_european_meetings(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    at.radio(key="match_view").set_value(ALL_CLUBS_VIEW).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="match_all_a").value == "Real Madrid"
    assert [s.value for s in at.selectbox if s.key.startswith("match_all_b")] == ["Barcelona"]
    assert at.multiselect(key="match_all_comps").value == ALL_COMPS

    expected = combined_h2h_matches(league, european, "Real Madrid", "Barcelona", cup_matches_df=cups)
    metrics = _metrics(at)
    assert metrics["Meetings"] == str(len(expected))
    assert metrics["Check"] == "adds up"
    tables = _tables(at)
    summary = [t for t in tables if "Competition" in t.columns and "Meetings" in t.columns][0]
    assert UCL in set(summary["Competition"]) and "La Liga" in set(summary["Competition"])
    assert summary["Competition"].iloc[-1] == "All competitions"
    history = [t for t in tables if "Round" in t.columns][0]
    assert list(history.columns) == ["Date", "Season", "Competition", "Round", "Home", "Score", "Away"]
    assert len(history) == len(expected)
    assert pd.to_datetime(history["Date"]).is_monotonic_decreasing
    captions = " ".join(c.value for c in at.caption)
    assert "1955" in captions and "1971" in captions and "Inter-Cities Fairs Cup" in captions and "2021" in captions


@pytest.mark.parametrize("club_a,club_b", [("Real Madrid", "Bayern Munich"), ("Valencia", "Arsenal")])
def test_match_page_cross_league_pairs(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame, club_a: str, club_b: str) -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    at.radio(key="match_view").set_value(ALL_CLUBS_VIEW).run()
    at.selectbox(key="match_all_a").set_value(club_a).run()
    b = [s for s in at.selectbox if s.key.startswith("match_all_b")][0]
    b.set_value(club_b).run()
    assert not at.exception, at.exception
    expected = combined_h2h_matches(league, european, club_a, club_b, cup_matches_df=cups)
    assert len(expected) > 0
    assert set(expected["competition"]) <= set(EUROPEAN_COMPETITIONS) | set(cups["competition"])
    assert _metrics(at)["Meetings"] == str(len(expected))
    assert any(s.value == f"{club_a} vs {club_b}" for s in at.subheader)


def test_match_page_competition_filter(league: pd.DataFrame, european: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    at.radio(key="match_view").set_value(ALL_CLUBS_VIEW).run()
    at.selectbox(key="match_all_a").set_value("Valencia").run()
    [s for s in at.selectbox if s.key.startswith("match_all_b")][0].set_value("Arsenal").run()

    at.multiselect(key="match_all_comps").set_value([UEL]).run()
    assert not at.exception, at.exception
    uel_only = combined_h2h_matches(league, european, "Valencia", "Arsenal", competitions=[UEL])
    assert _metrics(at)["Meetings"] == str(len(uel_only))
    history = [t for t in _tables(at) if "Round" in t.columns][0]
    assert set(history["Competition"]) == {UEL}

    at.multiselect(key="match_all_comps").set_value(["Domestic league"]).run()
    assert not at.exception, at.exception
    assert any("no meetings in the selected competitions" in i.value for i in at.info)

    at.multiselect(key="match_all_comps").set_value([]).run()
    assert not at.exception, at.exception
    assert any("at least one competition" in i.value for i in at.info)


def test_match_page_european_only_club_selectable() -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    at.radio(key="match_view").set_value(ALL_CLUBS_VIEW).run()
    options = at.selectbox(key="match_all_a").options
    assert "Celtic" in options and "Valencia" in options
    at.selectbox(key="match_all_a").set_value("Celtic").run()
    assert not at.exception, at.exception
    b = [s for s in at.selectbox if s.key.startswith("match_all_b")][0]
    b.set_value("Ajax").run()
    assert not at.exception, at.exception
    assert int(_metrics(at)["Meetings"]) >= 2


def test_club_comparison_default_snapshot_includes_european(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "club_comparison.py"), default_timeout=90).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="cmp_club_a").value == "Valencia"
    club_b = at.selectbox(key="cmp_club_b").value
    expected = combined_h2h_matches(league, european, "Valencia", club_b, cup_matches_df=cups)
    assert _metrics(at)["Meetings"] == str(len(expected))
    summary = [t for t in _tables(at) if "Competition" in t.columns and "Meetings" in t.columns][0]
    assert summary["Competition"].iloc[-1] == "All competitions"
    recent = [t for t in _tables(at) if "Round" in t.columns][0]
    assert list(recent.columns) == ["Date", "Season", "Competition", "Round", "Home", "Score", "Away"]
    assert pd.to_datetime(recent["Date"]).is_monotonic_decreasing


def test_club_comparison_cross_league_shows_european_meetings(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "club_comparison.py"), default_timeout=90).run()
    at.selectbox(key="cmp_league_b").set_value("Bundesliga").run()
    at.selectbox(key="cmp_club_b").set_value("Bayern Munich").run()
    assert not at.exception, at.exception
    expected = combined_h2h_matches(league, european, "Valencia", "Bayern Munich", cup_matches_df=cups)
    assert len(expected) > 0
    assert _metrics(at)["Meetings"] == str(len(expected))
    summary = [t for t in _tables(at) if "Competition" in t.columns and "Meetings" in t.columns][0]
    assert set(summary["Competition"]) & set(EUROPEAN_COMPETITIONS)
    assert not any("different domestic leagues" in i.value for i in at.info)


# ---------------------------------------------------------------------------
# Domestic cups in Head-to-Head
# ---------------------------------------------------------------------------
from soccer_story.european_h2h import DOMESTIC_CUP_COMPETITIONS  # noqa: E402

EXPECTED_CUPS = {
    "Copa del Rey", "FA Cup", "EFL Cup", "Coppa Italia", "DFB-Pokal",
    "Coupe de France", "Taça de Portugal", "KNVB Beker", "Copa do Brasil",
}


def test_domestic_cup_dataset_integrity(cups: pd.DataFrame, league: pd.DataFrame) -> None:
    assert list(cups.columns) == [
        "competition", "season", "date", "round", "home", "away",
        "home_goals", "away_goals", "source",
    ]
    assert set(cups["competition"]) == EXPECTED_CUPS
    assert set(cups["competition"]) <= set(DOMESTIC_CUP_COMPETITIONS)
    assert not cups.duplicated(["competition", "date", "home", "away"]).any()
    pair = cups.apply(lambda r: "|".join(sorted([r["home"], r["away"]])), axis=1)
    assert not cups.assign(_p=pair).duplicated(["competition", "date", "_p"]).any()
    for col in ("home_goals", "away_goals"):
        assert cups[col].notna().all()
        assert pd.api.types.is_integer_dtype(cups[col])
        assert (cups[col] >= 0).all()
    assert pd.to_datetime(cups["date"], format="%Y-%m-%d").notna().all()
    assert cups["season"].str.match(r"^\d{4}-\d{2}$").all()
    assert (cups["home"] != cups["away"]).all()
    names = pd.concat([cups["home"], cups["away"]])
    assert not names.str.contains("TBD", regex=False).any()
    # Look-alike clubs are not merged into league clubs.
    assert "Betis CF" in set(names)
    league_clubs = set(league["home"]) | set(league["away"])
    for club in ("Valencia", "Real Madrid", "Barcelona", "Man United", "Inter", "Bayern Munich",
                 "Paris SG", "Benfica", "Ajax", "Flamengo"):
        assert club in league_clubs and club in set(names)


def test_domestic_cup_coverage(cups: pd.DataFrame) -> None:
    spans = cups.groupby("competition")["season"].agg(["min", "max"])
    assert spans.loc["Copa del Rey", "min"] == "2003-04"
    assert spans.loc["FA Cup", "min"] == "2001-02"
    assert spans.loc["EFL Cup", "min"] == "2001-02"
    for comp in ("Coppa Italia", "DFB-Pokal", "Coupe de France", "KNVB Beker"):
        assert spans.loc[comp, "min"] == "2006-07"
    assert spans.loc["Taça de Portugal", "min"] == "2021-22"
    assert spans.loc["Copa do Brasil", "min"] == "2013-14"
    assert (spans["max"] == "2026-27").all()
    # The lone 2003-04 Copa del Rey entry is the final (ESPN labelled it with the end year).
    lone = cups[(cups["competition"] == "Copa del Rey") & (cups["season"] == "2003-04")]
    assert len(lone) == 1 and lone["round"].iloc[0] == "Final"


def test_domestic_cup_matches_agree_with_cup_matches_csv(cups: pd.DataFrame) -> None:
    recent = pd.read_csv(PROCESSED / "cup_matches.csv")
    recent = recent[(recent["status"] == "completed") & (recent["competition"] != UCL)]
    merged = recent.merge(cups, on=["competition", "date", "home", "away"], suffixes=("_r", "_h"))
    # Clubs deliberately kept separate (CD Extremadura, SD Logroñés) are the only name differences.
    assert len(merged) >= 0.98 * len(recent)
    assert (merged["home_goals_r"] == merged["home_goals_h"]).all()
    assert (merged["away_goals_r"] == merged["away_goals_h"]).all()


def _score(df: pd.DataFrame, date: str, home: str, away: str) -> tuple[int, int]:
    row = df[(df["date"] == date) & (df["home"] == home) & (df["away"] == away)]
    assert len(row) == 1, (date, home, away, len(row))
    return int(row["home_goals"].iloc[0]), int(row["away_goals"].iloc[0])


def test_famous_copa_del_rey_results(cups: pd.DataFrame) -> None:
    cdr = cups[cups["competition"] == "Copa del Rey"]
    assert _score(cdr, "2011-04-20", "Real Madrid", "Barcelona") == (1, 0)  # final, after extra time
    assert _score(cdr, "2014-04-16", "Real Madrid", "Barcelona") == (2, 1)  # final
    assert _score(cdr, "2025-04-26", "Barcelona", "Real Madrid") == (3, 2)  # final, after extra time
    assert _score(cdr, "2019-05-25", "Barcelona", "Valencia") == (1, 2)  # final
    assert _score(cdr, "2016-02-03", "Barcelona", "Valencia") == (7, 0)


def test_combined_h2h_includes_domestic_cups(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    base = combined_h2h_matches(league, european, "Real Madrid", "Barcelona")
    with_cups = combined_h2h_matches(league, european, "Real Madrid", "Barcelona", cup_matches_df=cups)
    assert len(base) == len(combined_h2h_matches(league, european, "Real Madrid", "Barcelona", cup_matches_df=None))
    assert "Copa del Rey" not in set(base["competition"])
    cdr = with_cups[with_cups["competition"] == "Copa del Rey"]
    assert len(cdr) == 11
    assert len(with_cups) == len(base) + 11
    assert list(with_cups.columns) == H2H_COLUMNS
    assert pd.to_datetime(with_cups["date"]).is_monotonic_decreasing
    assert not with_cups.duplicated(["competition", "date", "home", "away"]).any()

    val_barca = combined_h2h_matches(league, european, "Valencia", "Barcelona", cup_matches_df=cups)
    assert (val_barca["competition"] == "Copa del Rey").sum() == 10
    val_rm = combined_h2h_matches(league, european, "Valencia", "Real Madrid", cup_matches_df=cups)
    assert (val_rm["competition"] == "Copa del Rey").sum() == 2

    only_cups = combined_h2h_matches(
        league, european, "Real Madrid", "Barcelona", competitions=["Copa del Rey"], cup_matches_df=cups
    )
    assert set(only_cups["competition"]) == {"Copa del Rey"}


def test_summary_orders_league_cups_europe(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    h = combined_h2h_matches(league, european, "Real Madrid", "Barcelona", cup_matches_df=cups)
    summary = h2h_summary_by_competition(h, "Real Madrid", "Barcelona")
    comps = summary["competition"].tolist()
    assert comps[0] == "La Liga"
    assert comps.index("Copa del Rey") < comps.index(UCL)
    assert comps[-1] == "All competitions"
    assert summary.iloc[-1]["meetings"] == len(h)


def test_all_h2h_clubs_with_cups(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    base = all_h2h_clubs(league, european)
    assert all_h2h_clubs(league, european, None) == base
    with_cups = all_h2h_clubs(league, european, cups)
    assert set(base) <= set(with_cups)
    assert with_cups == sorted(with_cups)


def test_match_page_domestic_cups_filter(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "match.py"), default_timeout=90).run()
    assert "All clubs (League, Cups & Europe)" in at.radio(key="match_view").options
    at.radio(key="match_view").set_value(ALL_CLUBS_VIEW).run()
    assert not at.exception, at.exception
    captions = " ".join(c.value for c in at.caption)
    assert "Domestic cup coverage" in captions and "Copa del Rey" in captions and "Copa do Brasil" in captions

    at.multiselect(key="match_all_comps").set_value(["Domestic cups"]).run()
    assert not at.exception, at.exception
    cup_only = combined_h2h_matches(
        league, european, "Real Madrid", "Barcelona", competitions=["Copa del Rey"], cup_matches_df=cups
    )
    assert len(cup_only) == 11
    assert _metrics(at)["Meetings"] == "11"
    history = [t for t in _tables(at) if "Round" in t.columns][0]
    assert set(history["Competition"]) == {"Copa del Rey"}

    at.multiselect(key="match_all_comps").set_value(["Domestic league"]).run()
    assert not at.exception, at.exception
    league_only = combined_h2h_matches(league, european, "Real Madrid", "Barcelona", competitions=["La Liga"])
    assert _metrics(at)["Meetings"] == str(len(league_only))


def test_club_comparison_includes_copa_del_rey(league: pd.DataFrame, european: pd.DataFrame, cups: pd.DataFrame) -> None:
    at = AppTest.from_file(str(APP / "club_comparison.py"), default_timeout=90).run()
    at.selectbox(key="cmp_club_b").set_value("Barcelona").run()
    assert not at.exception, at.exception
    expected = combined_h2h_matches(league, european, "Valencia", "Barcelona", cup_matches_df=cups)
    without = combined_h2h_matches(league, european, "Valencia", "Barcelona")
    assert len(expected) == len(without) + 10
    assert _metrics(at)["Meetings"] == str(len(expected))
    summary = [t for t in _tables(at) if "Competition" in t.columns and "Meetings" in t.columns][0]
    assert "Copa del Rey" in set(summary["Competition"])
