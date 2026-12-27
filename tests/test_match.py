"""Match page: head-to-head logic and page smoke tests."""
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from soccer_story import head_to_head as h2h  # noqa: E402

MATCHES = pd.read_csv(ROOT / "data" / "processed" / "matches.csv")


def _toy():
    rows = [("A", "B", 3, 0, "2000-01-01"), ("B", "A", 2, 2, "2001-01-01"), ("A", "B", 1, 2, "2002-01-01"),
            ("B", "A", 0, 3, "2003-01-01"), ("A", "B", 4, 1, "2004-01-01"), ("A", "C", 9, 0, "2004-02-01")]
    d = pd.DataFrame(rows, columns=["home", "away", "home_goals", "away_goals", "date"])
    return d.assign(league="L", season="x", source="s")


def test_toy_fixture():
    f = h2h.fixture(_toy(), "L", "A", "B")
    assert len(f) == 5 and list(f.year) == [2000, 2001, 2002, 2003, 2004]
    r = h2h.record(f, "A", "B")
    assert r["meetings"] == 5 and r["draws"] == 1
    assert r["A"] == {"home_wins": 2, "away_wins": 1, "wins": 3} and r["B"] == {"home_wins": 0, "away_wins": 1, "wins": 1}
    assert r["A"]["wins"] + r["B"]["wins"] + r["draws"] == r["meetings"]
    assert h2h.last_win(f, "A", "home").iloc[0].year == 2004
    assert h2h.last_win(f, "A", "away").iloc[0].year == 2003
    assert h2h.last_win(f, "B", "home").empty
    assert h2h.last_win(f, "B", "away").iloc[0].year == 2002
    bw = h2h.biggest_wins(f, "A")  # 3-0 (2000), 0-3 away (2003), 4-1 (2004) all have margin 3: all kept
    assert list(bw.margin) == [3, 3, 3] and sorted(bw.year) == [2000, 2003, 2004]
    assert sorted(h2h.biggest_wins(f, "A", "home").year) == [2000, 2004]
    assert list(h2h.biggest_wins(f, "A", "away").year) == [2003]
    assert h2h.biggest_wins(f, "B", "home").empty
    assert len(h2h.last_n(f, 3)) == 3 and h2h.last_n(f, 3).iloc[0].year == 2004


def test_other_league_excluded():
    d = pd.concat([_toy(), _toy().assign(league="M")])
    assert len(h2h.fixture(d, "L", "A", "B")) == 5


def test_every_match_is_same_league_and_no_club_in_two_leagues():
    c = pd.concat([MATCHES[["home", "league"]].set_axis(["club", "league"], axis=1),
                   MATCHES[["away", "league"]].set_axis(["club", "league"], axis=1)]).drop_duplicates()
    assert c.groupby("club").league.nunique().max() == 1
    assert set(MATCHES.league) == {"Premier League", "Ligue 1", "Serie A", "La Liga", "Bundesliga",
                                   "Primeira Liga", "Eredivisie", "Süper Lig", "Brasileirão Série A"}


def test_real_madrid_barcelona_adds_up():
    f = h2h.fixture(MATCHES, "La Liga", "Real Madrid", "Barcelona")
    r = h2h.record(f, "Real Madrid", "Barcelona")
    assert r["meetings"] > 150
    assert r["Real Madrid"]["wins"] + r["Barcelona"]["wins"] + r["draws"] == r["meetings"]
    assert f.date.is_monotonic_increasing


def test_match_page_default_pair():
    at = AppTest.from_file(str(ROOT / "app" / "match.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert [s.value for s in at.selectbox] == ["La Liga", "Real Madrid", "Barcelona"]
    heads = " ".join(x.value for x in at.markdown)
    assert "scorer" not in heads.lower() and "Top 10" not in heads
    for h in ["1. Last result", "2. Last away win", "3. Last home win", "4. Biggest win", "5. Biggest home win", "6. Biggest away win", "9. Results in the last 10 games"]:
        assert h in heads, h
    assert "10. Results" not in heads


def _few_meetings_pair():
    best = None
    for lg, d in MATCHES.groupby("league"):
        k = d.assign(p=[tuple(sorted(x)) for x in zip(d.home, d.away)]).groupby("p").size()
        k = k[k <= 2]
        if len(k):
            return lg, *k.index[0], int(k.iloc[0])
    return best


def test_match_page_few_meetings_and_never_met():
    lg, a, b, n = _few_meetings_pair()
    at = AppTest.from_file(str(ROOT / "app" / "match.py"), default_timeout=60).run()
    at.selectbox[0].set_value(lg).run()
    assert not at.exception, at.exception
    at.selectbox[1].set_value(a).run()
    at.selectbox[2].set_value(b).run()
    assert not at.exception, at.exception
    assert [s.value for s in at.selectbox][1:] == [a, b]
    # untick "only clubs that have met" and pick a club that never met team 1
    d = MATCHES[MATCHES.league == lg]
    clubs = set(d.home) | set(d.away)
    met = set(d[d.home == a].away) | set(d[d.away == a].home)
    never = sorted(clubs - met - {a})
    at.checkbox[0].set_value(False).run()
    assert not at.exception, at.exception
    if never:
        at.selectbox[2].set_value(never[0]).run()
        assert not at.exception, at.exception
        assert any("never met" in w.value for w in at.warning)
