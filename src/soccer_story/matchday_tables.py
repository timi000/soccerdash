"""League tables by matchday (Overall, Home, Away, Form) for any league and season."""
from __future__ import annotations

import pandas as pd


def _official_map(official_fixtures, league: str, season: str) -> dict | None:
    if official_fixtures is None or official_fixtures.empty:
        return None
    fx = official_fixtures[(official_fixtures["league"] == league) & (official_fixtures["season"] == season)]
    if fx.empty:
        return None
    return {(h, a): int(m) for h, a, m in zip(fx["home_team"], fx["away_team"], fx["matchday"])}


def season_team_games(
    matches: pd.DataFrame, league: str, season: str, official_fixtures: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Return one row per (team, matchday) ordered chronologically for a league-season.

    Matches the convention used in points_by_matchday.csv: a team's k-th league
    match of the season (sorted by date) is its Matchday k.
    """
    sub = matches[(matches["league"] == league) & (matches["season"] == season)].copy()
    if sub.empty:
        return pd.DataFrame(
            columns=["team", "opponent", "is_home", "date", "gf", "ga", "w", "d", "l", "pts", "matchday"]
        )
    sub["date"] = pd.to_datetime(sub["date"])
    sub = sub.sort_values(["date", "home", "away"]).reset_index(drop=True)

    home = pd.DataFrame({
        "team": sub["home"],
        "opponent": sub["away"],
        "is_home": True,
        "date": sub["date"],
        "gf": sub["home_goals"].astype(int),
        "ga": sub["away_goals"].astype(int),
    })
    away = pd.DataFrame({
        "team": sub["away"],
        "opponent": sub["home"],
        "is_home": False,
        "date": sub["date"],
        "gf": sub["away_goals"].astype(int),
        "ga": sub["home_goals"].astype(int),
    })
    games = pd.concat([home, away], ignore_index=True)
    games = games.sort_values(["team", "date", "is_home"], ascending=[True, True, False]).reset_index(drop=True)
    games["w"] = (games["gf"] > games["ga"]).astype(int)
    games["d"] = (games["gf"] == games["ga"]).astype(int)
    games["l"] = (games["gf"] < games["ga"]).astype(int)
    games["pts"] = 3 * games["w"] + games["d"]
    games["matchday"] = games.groupby("team").cumcount() + 1
    games["official"] = False
    omap = _official_map(official_fixtures, league, season)
    if omap:
        keys = [
            (t, o) if h else (o, t)
            for t, o, h in zip(games["team"], games["opponent"], games["is_home"])
        ]
        off = pd.Series([omap.get(k) for k in keys], index=games.index)
        has = off.notna()
        games.loc[has, "matchday"] = off[has].astype(int)
        games.loc[has, "official"] = True
    return games


def _aggregate_table(games: pd.DataFrame, all_teams: list[str]) -> pd.DataFrame:
    if games.empty:
        df = pd.DataFrame({
            "team": all_teams,
            "played": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "gd": 0, "pts": 0, "ppg": 0.0,
        })
    else:
        g = games.groupby("team", as_index=False).agg(
            played=("pts", "size"),
            w=("w", "sum"),
            d=("d", "sum"),
            l=("l", "sum"),
            gf=("gf", "sum"),
            ga=("ga", "sum"),
            pts=("pts", "sum"),
        )
        missing = [t for t in all_teams if t not in set(g["team"])]
        if missing:
            pad = pd.DataFrame({
                "team": missing, "played": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "pts": 0,
            })
            g = pd.concat([g, pad], ignore_index=True)
        g["gd"] = g["gf"] - g["ga"]
        g["ppg"] = (g["pts"] / g["played"].where(g["played"] > 0)).fillna(0.0).round(2)
        df = g
    df = df.sort_values(["pts", "gd", "gf", "team"], ascending=[False, False, False, True]).reset_index(drop=True)
    df.insert(0, "position", range(1, len(df) + 1))
    return df[["position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "ppg"]]


def tables_at_matchday(
    matches: pd.DataFrame, league: str, season: str, matchday: int,
    official_fixtures: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (overall_table, home_table, away_table) as of matchday.

    Uses each team's first matchday games of the season, so Home P + Away P == Overall P
    and Home Pts + Away Pts == Overall Pts for every club.
    """
    games = season_team_games(matches, league, season, official_fixtures)
    if games.empty:
        empty = pd.DataFrame(columns=["position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "ppg"])
        return empty, empty, empty
    all_teams = sorted(games["team"].unique().tolist())
    upto = games[games["matchday"] <= matchday]
    overall = _aggregate_table(upto, all_teams)
    home = _aggregate_table(upto[upto["is_home"]], all_teams)
    away = _aggregate_table(upto[~upto["is_home"]], all_teams)
    return overall, home, away


def form_table_at_matchday(
    matches: pd.DataFrame, league: str, season: str, matchday: int, window: int = 8,
    official_fixtures: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return a form table covering each team's last `window` matches up to `matchday`.

    For each team, takes matchdays `max(1, matchday - window + 1) .. matchday` (up to
    `window` matches), and includes a `form` string ordered oldest -> newest.
    """
    cols = ["position", "team", "played", "w", "d", "l", "gf", "ga", "gd", "pts", "ppg", "form"]
    games = season_team_games(matches, league, season, official_fixtures)
    if games.empty:
        return pd.DataFrame(columns=cols)
    all_teams = sorted(games["team"].unique().tolist())
    # each club's last `window` played matches with matchday <= N, ordered by date
    win_games = (
        games[games["matchday"] <= matchday]
        .sort_values(["team", "date", "matchday"])
        .groupby("team")
        .tail(int(window))
        .copy()
    )
    tbl = _aggregate_table(win_games, all_teams)
    if win_games.empty:
        tbl["form"] = ""
        return tbl[cols]
    win_games["res"] = "D"
    win_games.loc[win_games["w"] == 1, "res"] = "W"
    win_games.loc[win_games["l"] == 1, "res"] = "L"
    form_map = (
        win_games.sort_values(["team", "date", "matchday"])
        .groupby("team")["res"]
        .apply(lambda s: " ".join(s.tolist()))
        .to_dict()
    )
    tbl["form"] = tbl["team"].map(lambda t: form_map.get(t, ""))
    return tbl[cols]


def max_matchday(
    matches: pd.DataFrame, league: str, season: str, official_fixtures: pd.DataFrame | None = None
) -> int:
    """Latest matchday of the season.

    With an official calendar: the highest official matchday where at least
    n_teams // 4 matches (half a round) are played, so a couple of brought-forward
    games (e.g. La Liga 2026-27 MD 23) don't jump the season ahead.
    Otherwise: the most games any club has played.
    """
    games = season_team_games(matches, league, season, official_fixtures)
    if games.empty:
        return 0
    if games["official"].any():
        n_teams = games["team"].nunique()
        per_md = games[games["is_home"] & games["official"]].groupby("matchday").size()
        ok = per_md[per_md >= max(1, n_teams // 4)]
        if not ok.empty:
            return int(ok.index.max())
    return int(games["matchday"].max())


max_matchday_for_season = max_matchday
