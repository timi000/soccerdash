"""Home / away advantage and goals per game, by league and season, from the match results.

Everything is computed from raw match rows (home, away, home_goals, away_goals, league, season).
Counts come first; every rate is derived from counts so seasons can be pooled exactly (see `rolling`).
"""
from __future__ import annotations

import pandas as pd

COUNTS = ["matches", "home_wins", "draws", "away_wins", "home_goals", "away_goals"]
# a season with fewer than this share of a full home-and-away schedule (clubs in the data) is flagged
PARTIAL_SHARE = 0.9


def season_counts(matches: pd.DataFrame) -> pd.DataFrame:
    """One row per league and season with match, result and goal counts, plus completeness flags.

    `expected` is a full double round-robin of the clubs seen in that league-season (teams * (teams - 1));
    `partial` is True when fewer than 90% of those matches are in the data, or when it is the league's
    latest season and not all expected matches have been played (season in progress).
    """
    m = matches
    d = pd.DataFrame({
        "league": m.league, "season": m.season,
        "home_win": (m.home_goals > m.away_goals).astype(int),
        "draw": (m.home_goals == m.away_goals).astype(int),
        "away_win": (m.home_goals < m.away_goals).astype(int),
        "hg": m.home_goals, "ag": m.away_goals,
    })
    c = d.groupby(["league", "season"], as_index=False).agg(
        matches=("draw", "size"), home_wins=("home_win", "sum"), draws=("draw", "sum"),
        away_wins=("away_win", "sum"), home_goals=("hg", "sum"), away_goals=("ag", "sum"))
    teams = (pd.concat([m[["league", "season", "home"]].rename(columns={"home": "t"}),
                        m[["league", "season", "away"]].rename(columns={"away": "t"})])
             .groupby(["league", "season"]).t.nunique().rename("teams").reset_index())
    c = c.merge(teams, on=["league", "season"])
    c["expected"] = c.teams * (c.teams - 1)
    latest = c.groupby("league").season.transform("max")
    c["in_progress"] = (c.season == latest) & (c.matches < c.expected)
    c["partial"] = c.in_progress | (c.matches < PARTIAL_SHARE * c.expected)
    c["start_year"] = c.season.str[:4].astype(int)
    return c.sort_values(["league", "start_year"]).reset_index(drop=True)


def rates(c: pd.DataFrame, win_points: int = 3) -> pd.DataFrame:
    """Add rates to a frame that has the COUNTS columns. `win_points` is 3 (modern) or 2 (historical rule)."""
    r = c.copy()
    n = r.matches.where(r.matches > 0)
    dec = (r.home_wins + r.away_wins).where((r.home_wins + r.away_wins) > 0)
    r["home_win_pct"] = 100 * r.home_wins / n
    r["draw_pct"] = 100 * r.draws / n
    r["away_win_pct"] = 100 * r.away_wins / n
    r["home_decisive_pct"] = 100 * r.home_wins / dec   # share of matches that had a winner won by the home side
    r["away_decisive_pct"] = 100 * r.away_wins / dec
    r["home_ppg"] = (win_points * r.home_wins + r.draws) / n
    r["away_ppg"] = (win_points * r.away_wins + r.draws) / n
    r["ppg_gap"] = r.home_ppg - r.away_ppg
    r["home_gpg"] = r.home_goals / n
    r["away_gpg"] = r.away_goals / n
    r["goals_pg"] = (r.home_goals + r.away_goals) / n
    r["goal_gap"] = r.home_gpg - r.away_gpg
    return r


def rolling(c: pd.DataFrame, window: int) -> pd.DataFrame:
    """Pool counts over the last `window` available seasons of each league (window 1 = no smoothing).

    Pooling counts (not averaging rates) weights each season by its matches. The result keeps the
    league, season and start_year of the window's last season.
    """
    if window <= 1:
        return c.copy()
    out = []
    for _, g in c.sort_values(["league", "start_year"]).groupby("league"):
        g = g.copy()
        for col in COUNTS:
            g[col] = g[col].rolling(window, min_periods=window).sum()
        out.append(g.dropna(subset=["matches"]))
    return pd.concat(out, ignore_index=True) if out else c.iloc[0:0]


def pooled(c: pd.DataFrame, by: str | None = "league", win_points: int = 3) -> pd.DataFrame:
    """Total counts over every season in `c` (optionally per league), with rates."""
    if by is None:
        t = c[COUNTS].sum().to_frame().T
    else:
        t = c.groupby(by, as_index=False)[COUNTS].sum()
    return rates(t, win_points)
