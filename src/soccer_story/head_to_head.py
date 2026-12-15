"""Head-to-head helpers for the Match page: all league meetings between two clubs of one league."""
from __future__ import annotations

import pandas as pd

COLS = ["date", "season", "year", "home", "away", "home_goals", "away_goals", "score", "winner"]


def fixture(matches: pd.DataFrame, league: str, a: str, b: str) -> pd.DataFrame:
    """Every meeting of a and b in `league` (either venue), oldest first. `winner` is a club name or 'Draw'."""
    m = matches[(matches.league == league)
                & (((matches.home == a) & (matches.away == b)) | ((matches.home == b) & (matches.away == a)))].copy()
    m["date"] = pd.to_datetime(m["date"])
    m = m.sort_values(["date", "home"], kind="stable").reset_index(drop=True)
    m["year"] = m["date"].dt.year
    m["score"] = m.home_goals.astype(int).astype(str) + "-" + m.away_goals.astype(int).astype(str)
    m["winner"] = "Draw"
    m.loc[m.home_goals > m.away_goals, "winner"] = m.home
    m.loc[m.home_goals < m.away_goals, "winner"] = m.away
    return m[COLS]


def wins(f: pd.DataFrame, club: str, venue: str | None = None) -> pd.DataFrame:
    """Meetings won by `club`; venue 'home', 'away' or None (either). Adds `margin` and `venue`."""
    w = f[f.winner == club].copy()
    w["venue"] = w.home.map(lambda h: "home" if h == club else "away")
    w["margin"] = (w.home_goals - w.away_goals).abs()
    return w if venue is None else w[w.venue == venue]


def last_win(f: pd.DataFrame, club: str, venue: str) -> pd.DataFrame:
    """Most recent win for `club` at `venue` (0 or 1 row)."""
    w = wins(f, club, venue)
    return w.sort_values("date").tail(1)


def biggest_wins(f: pd.DataFrame, club: str, venue: str | None = None) -> pd.DataFrame:
    """All wins sharing the largest margin for `club` (newest first); empty if the club never won there."""
    w = wins(f, club, venue)
    if w.empty:
        return w
    return w[w.margin == w.margin.max()].sort_values("date", ascending=False)


def record(f: pd.DataFrame, a: str, b: str) -> dict:
    """Totals so the record adds up: meetings = wins of a + wins of b + draws."""
    return {"meetings": len(f), "draws": int((f.winner == "Draw").sum()),
            **{c: {"home_wins": len(wins(f, c, "home")), "away_wins": len(wins(f, c, "away")),
                   "wins": len(wins(f, c))} for c in (a, b)}}


def last_n(f: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return f.sort_values("date", ascending=False).head(n)
