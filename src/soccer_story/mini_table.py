"""League table calculator: a mini-table built only from matches between a chosen set of clubs,
in one season or combined over several seasons of the same league.

Rules (same as matchday.cumulative_points / matchday.final_tables, so a full-season selection
reproduces data/processed/league_tables.csv):
- 3 points per win, 1 per draw, for EVERY season (eras comparable; no 2-point history).
- Order: points, goal difference, goals for (all descending). Remaining ties keep alphabetical
  order of the club name; there is no head-to-head or fair-play tie-break.
"""
from __future__ import annotations

import pandas as pd

COLUMNS = ["position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts"]


def _as_list(seasons) -> list[str]:
    return [seasons] if isinstance(seasons, str) else sorted(set(seasons))


def season_label(seasons) -> str:
    """'2008-09' for one season, '2005-06 to 2008-09 (4 seasons)' for several."""
    ss = _as_list(seasons)
    if len(ss) == 1:
        return ss[0]
    return f"{ss[0]} to {ss[-1]} ({len(ss)} seasons)"


def season_matches(matches: pd.DataFrame, league: str, seasons) -> pd.DataFrame:
    return matches[(matches.league == league) & matches.season.isin(_as_list(seasons))]


def teams_in(matches: pd.DataFrame, league: str, seasons) -> list[str]:
    """Clubs that appear in the league in any of the given seasons."""
    m = season_matches(matches, league, seasons)
    return sorted(set(m.home) | set(m.away))


def counted_matches(matches: pd.DataFrame, league: str, seasons, teams) -> pd.DataFrame:
    """Matches of the league in the given season(s) where BOTH clubs are in the selected set, in date order."""
    m = season_matches(matches, league, seasons)
    sel = set(teams)
    m = m[m.home.isin(sel) & m.away.isin(sel)].copy()
    m["date"] = pd.to_datetime(m["date"], errors="coerce")
    return m.sort_values(["date", "home", "away"], kind="stable").reset_index(drop=True)


def mini_table(counted: pd.DataFrame, teams) -> pd.DataFrame:
    """Table for the selected teams from already-filtered matches. Teams with no match show zeros."""
    home = pd.DataFrame({"team": counted.home, "gf": counted.home_goals, "ga": counted.away_goals})
    away = pd.DataFrame({"team": counted.away, "gf": counted.away_goals, "ga": counted.home_goals})
    t = pd.concat([home, away], ignore_index=True)
    t["w"] = (t.gf > t.ga).astype(int)
    t["d"] = (t.gf == t.ga).astype(int)
    t["l"] = (t.gf < t.ga).astype(int)
    t["played"] = 1
    g = t.groupby("team")[["played", "w", "d", "l", "gf", "ga"]].sum()
    g = g.reindex(sorted(set(teams)), fill_value=0).astype(int)
    g["gd"] = g.gf - g.ga
    g["pts"] = 3 * g.w + g.d
    g = g.reset_index().rename(columns={"index": "team"})
    g = g.sort_values(["pts", "gd", "gf", "team"], ascending=[False, False, False, True], kind="stable")
    g["position"] = range(1, len(g) + 1)
    return g[COLUMNS].reset_index(drop=True)


def calculate(matches: pd.DataFrame, league: str, seasons, teams) -> tuple[pd.DataFrame, pd.DataFrame]:
    c = counted_matches(matches, league, seasons, teams)
    return mini_table(c, teams), c


def possible_matches(n_teams: int) -> int:
    """Home-and-away fixtures between n clubs: n * (n - 1)."""
    return n_teams * (n_teams - 1)
