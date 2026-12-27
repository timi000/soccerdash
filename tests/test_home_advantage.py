"""Home / away advantage: metric logic on a toy fixture, real-data sanity checks and page smoke tests."""
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from soccer_story import home_advantage as ha  # noqa: E402

PAGE = str(ROOT / "app" / "goals_per_game.py")
MATCHES = pd.read_csv(ROOT / "data" / "processed" / "matches.csv")


def _toy():
    # league L, two seasons; 3 teams A, B, C -> full season = 6 matches
    rows = [("A", "B", 2, 0), ("B", "A", 1, 1), ("A", "C", 0, 3), ("C", "A", 2, 2), ("B", "C", 1, 0), ("C", "B", 0, 1)]
    s1 = pd.DataFrame(rows, columns=["home", "away", "home_goals", "away_goals"]).assign(league="L", season="2000-01")
    s2 = pd.DataFrame([rows[0], rows[2], rows[4]], columns=["home", "away", "home_goals", "away_goals"]).assign(league="L", season="2001-02")
    return pd.concat([s1, s2], ignore_index=True)


def test_counts_and_rates_toy():
    c = ha.season_counts(_toy())
    a = c[c.season == "2000-01"].iloc[0]
    # home wins: A-B, B-C, C-B(0-1 is away win) -> A-B 2-0 H, B-A 1-1 D, A-C 0-3 away, C-A 2-2 D, B-C 1-0 H, C-B 0-1 away
    assert (a.matches, a.home_wins, a.draws, a.away_wins) == (6, 2, 2, 2)
    assert (a.home_goals, a.away_goals) == (6, 7)
    assert a.teams == 3 and a.expected == 6 and not a.partial
    r = ha.rates(c, 3)
    x = r[r.season == "2000-01"].iloc[0]
    assert abs(x.home_win_pct - 100 / 3) < 1e-9 and abs(x.home_win_pct + x.draw_pct + x.away_win_pct - 100) < 1e-9
    assert abs(x.home_ppg - (3 * 2 + 2) / 6) < 1e-9 and abs(x.away_ppg - (3 * 2 + 2) / 6) < 1e-9 and abs(x.ppg_gap) < 1e-9
    assert abs(x.home_decisive_pct - 50) < 1e-9 and abs(x.home_decisive_pct + x.away_decisive_pct - 100) < 1e-9
    assert abs(x.goals_pg - 13 / 6) < 1e-9 and abs(x.home_gpg + x.away_gpg - x.goals_pg) < 1e-9
    assert abs(ha.rates(c, 2).query("season == '2000-01'").iloc[0].home_ppg - (2 * 2 + 2) / 6) < 1e-9


def test_partial_flags_and_rolling():
    c = ha.season_counts(_toy())
    b = c[c.season == "2001-02"].iloc[0]
    assert b.partial and b.in_progress and b.matches == 3 and b.expected == 6
    pooled = ha.rolling(c, 2)
    assert len(pooled) == 1 and pooled.iloc[0].matches == 9 and pooled.iloc[0].season == "2001-02"
    assert pooled.iloc[0].home_wins == 4  # exact pooling of counts, not an average of rates
    assert len(ha.rolling(c, 1)) == len(c)


def test_real_data_consistency():
    c = ha.season_counts(MATCHES)
    assert c.matches.sum() == len(MATCHES)
    assert (c.home_wins + c.draws + c.away_wins == c.matches).all()
    assert c.home_goals.sum() == MATCHES.home_goals.sum() and c.away_goals.sum() == MATCHES.away_goals.sum()
    r = ha.rates(c)
    assert r.home_win_pct.between(0, 100).all() and r.goals_pg.between(0.5, 6).all()
    assert set(c.league) == {"Premier League", "Ligue 1", "Serie A", "La Liga", "Bundesliga",
                             "Primeira Liga", "Eredivisie", "Süper Lig", "Brasileirão Série A"}
    # football has a home edge in every league taken as a whole
    whole = ha.pooled(c)
    assert (whole.home_ppg > whole.away_ppg).all()
    # the running 2026-27 season is flagged; Brazil's 2026 calendar season is already complete
    cur = c[c.season == "2026-27"]
    assert cur[cur.league != "Brasileirão Série A"].in_progress.all()
    assert not cur[cur.league == "Brasileirão Série A"].in_progress.any()


def test_page_runs_and_filters():
    at = AppTest.from_file(PAGE, default_timeout=90).run()
    assert not at.exception, at.exception
    titles = " ".join(x.value for x in at.title)
    assert "Goals per game" in titles
    assert "Home and away" not in titles
    at.multiselect(key="gpg_leagues").set_value(["La Liga"]).run()
    assert not at.exception, at.exception
    at.slider(key="gpg_window").set_value(5).run()
    assert not at.exception, at.exception
    at.toggle(key="gpg_hide_partial").set_value(True).run()
    assert not at.exception, at.exception
    at.select_slider(key="gpg_seasons").set_range("1990-91", "2010-11").run()
    assert not at.exception, at.exception
    at.multiselect(key="gpg_leagues").set_value([]).run()
    assert not at.exception, at.exception

