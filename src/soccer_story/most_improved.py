"""Most improved clubs: Same-Matchday YoY and Full Season-over-Season comparisons."""
from __future__ import annotations

import pandas as pd

from soccer_story.club_names import sort_leagues
from soccer_story.matchday_tables import tables_at_matchday


def previous_season(season: str) -> str:
    """Return the immediately preceding season string, e.g. '2026-27' -> '2025-26'."""
    start = int(str(season).split("-")[0]) - 1
    end_two = str(start + 1)[-2:]
    return f"{start}-{end_two}"


def completed_seasons(league_tables: pd.DataFrame, league: str | None = None) -> list[str]:
    """Return completed seasons (sorted newest-first) for a league or across all leagues."""
    sub = league_tables if not league or league == "All leagues" else league_tables[league_tables["league"] == league]
    if sub.empty:
        return []
    stats = sub.groupby(["league", "season"]).agg(
        n_teams=("team", "nunique"), max_played=("played", "max")
    ).reset_index()
    done = stats["max_played"] >= 0.6 * (2 * (stats["n_teams"] - 1))
    # Across leagues, a season counts as completed only once every league in it is done.
    by_season = done.groupby(stats["season"]).all()
    return sorted(by_season[by_season].index.tolist(), reverse=True)


def same_matchday_yoy(
    matches: pd.DataFrame, league: str | None, season: str, matchday: int,
    official_fixtures: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare each club at `matchday` in `season` vs the same `matchday` in `previous_season(season)`.

    Returns `(compared_df, new_clubs_df)`.
    `delta_pos = prev_pos - cur_pos` so positive means climbed up the table.
    """
    prev_s = previous_season(season)
    leagues = (
        sort_leagues(matches["league"].dropna().unique().tolist())
        if (not league or league == "All leagues")
        else [league]
    )

    comp_parts = []
    new_parts = []
    for lg in leagues:
        cur_tbl, _, _ = tables_at_matchday(matches, lg, season, matchday, official_fixtures)
        prev_tbl, _, _ = tables_at_matchday(matches, lg, prev_s, matchday, official_fixtures)
        if cur_tbl.empty:
            continue
        cur_tbl = cur_tbl.assign(league=lg)
        if prev_tbl.empty:
            new_parts.append(cur_tbl[["league", "team", "position", "played", "pts", "gd", "ppg"]])
            continue

        merged = cur_tbl.merge(
            prev_tbl[["team", "position", "played", "pts", "gd", "ppg"]],
            on="team",
            how="left",
            suffixes=("", "_prev"),
        )
        has_prev = merged["pts_prev"].notna()
        in_both = merged[has_prev].copy()
        only_cur = merged[~has_prev].copy()

        if not in_both.empty:
            in_both["pos_prev"] = in_both["position_prev"].astype(int)
            in_both["pts_prev"] = in_both["pts_prev"].astype(int)
            in_both["gd_prev"] = in_both["gd_prev"].astype(int)
            in_both["played_prev"] = in_both["played_prev"].astype(int)
            in_both["delta_pts"] = in_both["pts"] - in_both["pts_prev"]
            in_both["delta_ppg"] = (in_both["ppg"] - in_both["ppg_prev"]).round(2)
            in_both["delta_gd"] = in_both["gd"] - in_both["gd_prev"]
            in_both["delta_pos"] = in_both["pos_prev"] - in_both["position"]
            comp_parts.append(in_both[[
                "league", "team", "played", "position", "pos_prev", "delta_pos",
                "pts", "pts_prev", "delta_pts", "ppg", "ppg_prev", "delta_ppg",
                "gd", "gd_prev", "delta_gd",
            ]])
        if not only_cur.empty:
            new_parts.append(only_cur[["league", "team", "position", "played", "pts", "gd", "ppg"]])

    comp_cols = [
        "league", "team", "played", "position", "pos_prev", "delta_pos",
        "pts", "pts_prev", "delta_pts", "ppg", "ppg_prev", "delta_ppg",
        "gd", "gd_prev", "delta_gd",
    ]
    new_cols = ["league", "team", "position", "played", "pts", "gd", "ppg"]

    compared = (
        pd.concat(comp_parts, ignore_index=True)
        .sort_values(["delta_pts", "delta_gd", "delta_pos", "team"], ascending=[False, False, False, True])
        .reset_index(drop=True)
        if comp_parts
        else pd.DataFrame(columns=comp_cols)
    )
    if not compared.empty:
        compared.insert(0, "rank", range(1, len(compared) + 1))

    new_clubs = (
        pd.concat(new_parts, ignore_index=True)
        .sort_values(["pts", "gd", "team"], ascending=[False, False, True])
        .reset_index(drop=True)
        if new_parts
        else pd.DataFrame(columns=new_cols)
    )
    return compared, new_clubs


def full_season_yoy(
    league_tables: pd.DataFrame, league: str | None, season: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare final standings of `season` vs `previous_season(season)`."""
    prev_s = previous_season(season)
    leagues = (
        sort_leagues(league_tables["league"].dropna().unique().tolist())
        if (not league or league == "All leagues")
        else [league]
    )

    comp_parts = []
    new_parts = []
    for lg in leagues:
        cur = league_tables[(league_tables["league"] == lg) & (league_tables["season"] == season)].copy()
        prev = league_tables[(league_tables["league"] == lg) & (league_tables["season"] == prev_s)].copy()
        if cur.empty:
            continue
        cur["ppg"] = (cur["pts"] / cur["played"].where(cur["played"] > 0)).fillna(0.0).round(2)
        if prev.empty:
            new_parts.append(cur[["league", "team", "position", "played", "pts", "gd", "ppg"]])
            continue
        prev["ppg"] = (prev["pts"] / prev["played"].where(prev["played"] > 0)).fillna(0.0).round(2)
        merged = cur.merge(
            prev[["team", "position", "played", "pts", "gd", "ppg"]],
            on="team",
            how="left",
            suffixes=("", "_prev"),
        )
        has_prev = merged["pts_prev"].notna()
        in_both = merged[has_prev].copy()
        only_cur = merged[~has_prev].copy()

        if not in_both.empty:
            in_both["pos_prev"] = in_both["position_prev"].astype(int)
            in_both["pts_prev"] = in_both["pts_prev"].astype(int)
            in_both["gd_prev"] = in_both["gd_prev"].astype(int)
            in_both["delta_pts"] = in_both["pts"] - in_both["pts_prev"]
            in_both["delta_ppg"] = (in_both["ppg"] - in_both["ppg_prev"]).round(2)
            in_both["delta_gd"] = in_both["gd"] - in_both["gd_prev"]
            in_both["delta_pos"] = in_both["pos_prev"] - in_both["position"]
            comp_parts.append(in_both[[
                "league", "team", "played", "position", "pos_prev", "delta_pos",
                "pts", "pts_prev", "delta_pts", "ppg", "ppg_prev", "delta_ppg",
                "gd", "gd_prev", "delta_gd",
            ]])
        if not only_cur.empty:
            new_parts.append(only_cur[["league", "team", "position", "played", "pts", "gd", "ppg"]])

    comp_cols = [
        "league", "team", "played", "position", "pos_prev", "delta_pos",
        "pts", "pts_prev", "delta_pts", "ppg", "ppg_prev", "delta_ppg",
        "gd", "gd_prev", "delta_gd",
    ]
    new_cols = ["league", "team", "position", "played", "pts", "gd", "ppg"]

    compared = (
        pd.concat(comp_parts, ignore_index=True)
        .sort_values(["delta_pts", "delta_gd", "delta_pos", "team"], ascending=[False, False, False, True])
        .reset_index(drop=True)
        if comp_parts
        else pd.DataFrame(columns=comp_cols)
    )
    if not compared.empty:
        compared.insert(0, "rank", range(1, len(compared) + 1))

    new_clubs = (
        pd.concat(new_parts, ignore_index=True)
        .sort_values(["pts", "gd", "team"], ascending=[False, False, True])
        .reset_index(drop=True)
        if new_parts
        else pd.DataFrame(columns=new_cols)
    )
    return compared, new_clubs


def biggest_historical_turnarounds(
    league_tables: pd.DataFrame, league: str | None = None, top_n: int = 20, min_season: str = "1995-96"
) -> pd.DataFrame:
    """Return the biggest single-season points turnarounds across completed seasons."""
    sub = league_tables if (not league or league == "All leagues") else league_tables[league_tables["league"] == league]
    full_seasons = set(completed_seasons(league_tables, league))
    sub = sub[sub["season"].isin(full_seasons) & (sub["season"] >= min_season)].copy()
    if sub.empty:
        return pd.DataFrame(columns=[
            "rank", "league", "season", "prev_season", "team",
            "position", "pos_prev", "delta_pos", "pts", "pts_prev", "delta_pts", "delta_gd",
        ])
    sub["prev_season"] = sub["season"].map(previous_season)
    prev_lookup = league_tables[league_tables["season"].isin(full_seasons)][
        ["league", "season", "team", "position", "played", "pts", "gd"]
    ].rename(columns={
        "season": "prev_season", "position": "pos_prev", "played": "played_prev",
        "pts": "pts_prev", "gd": "gd_prev",
    })
    m = sub.merge(prev_lookup, on=["league", "prev_season", "team"], how="inner")
    # Only compare seasons with identical match count so 38-game vs 42-game transitions don't distort
    m = m[m["played"] == m["played_prev"]].copy()
    if m.empty:
        return pd.DataFrame(columns=[
            "rank", "league", "season", "prev_season", "team",
            "position", "pos_prev", "delta_pos", "pts", "pts_prev", "delta_pts", "delta_gd",
        ])
    m["delta_pts"] = m["pts"] - m["pts_prev"]
    m["delta_gd"] = m["gd"] - m["gd_prev"]
    m["delta_pos"] = m["pos_prev"] - m["position"]
    out = (
        m.sort_values(["delta_pts", "delta_gd", "delta_pos", "team"], ascending=[False, False, False, True])
        .head(top_n)
        .reset_index(drop=True)
    )
    out.insert(0, "rank", range(1, len(out) + 1))
    return out[[
        "rank", "league", "season", "prev_season", "team",
        "position", "pos_prev", "delta_pos", "pts", "pts_prev", "delta_pts", "delta_gd",
    ]]
