"""Player statistics helpers: per-90 enrichment, league leaders, club squads, and player comparison."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

LEAGUE_ORDER: list[str] = [
    "La Liga",
    "Premier League",
    "Serie A",
    "Bundesliga",
    "Ligue 1",
]
_LEAGUE_RANK: dict[str, int] = {lg: i for i, lg in enumerate(LEAGUE_ORDER)}

POSITION_ORDER: list[str] = ["FW", "MF", "DF", "GK"]
POSITION_LABELS: dict[str, str] = {
    "FW": "Forward",
    "MF": "Midfielder",
    "DF": "Defender",
    "GK": "Goalkeeper",
}


def _safe_per_90(series: pd.Series, minutes: pd.Series) -> pd.Series:
    vals = pd.to_numeric(series, errors="coerce")
    mins = pd.to_numeric(minutes, errors="coerce")
    valid = mins > 0
    out = pd.Series(np.nan, index=series.index, dtype="float64")
    out.loc[valid] = (vals.loc[valid] / mins.loc[valid]) * 90.0
    return out


def enrich_per_90(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df enriched with per-90 rates and finishing overperformance.

    Computes: goals_p90, assists_p90, ga_p90, xg_p90, xa_p90, shots_p90,
    key_passes_p90, npg_p90, sot_p90, and g_minus_xg.
    Sets NaN whenever minutes <= 0 or the underlying column is missing/NaN.
    """
    out = df.copy()
    if out.empty:
        for col in (
            "goals_assists",
            "goals_p90",
            "assists_p90",
            "ga_p90",
            "xg_p90",
            "xa_p90",
            "shots_p90",
            "key_passes_p90",
            "npg_p90",
            "sot_p90",
            "g_minus_xg",
        ):
            if col not in out.columns:
                out[col] = pd.Series(dtype="float64")
        return out

    mins = pd.to_numeric(out["minutes"], errors="coerce") if "minutes" in out.columns else pd.Series(0.0, index=out.index)
    goals = pd.to_numeric(out["goals"], errors="coerce") if "goals" in out.columns else pd.Series(np.nan, index=out.index)
    assists = pd.to_numeric(out["assists"], errors="coerce") if "assists" in out.columns else pd.Series(np.nan, index=out.index)

    if "goals_assists" not in out.columns:
        out["goals_assists"] = goals.fillna(0) + assists.fillna(0)
    ga = pd.to_numeric(out["goals_assists"], errors="coerce")

    out["goals_p90"] = _safe_per_90(goals, mins)
    out["assists_p90"] = _safe_per_90(assists, mins)
    out["ga_p90"] = _safe_per_90(ga, mins)

    for src_col, p90_col in (
        ("xg", "xg_p90"),
        ("xa", "xa_p90"),
        ("shots", "shots_p90"),
        ("key_passes", "key_passes_p90"),
        ("npg", "npg_p90"),
        ("shots_on_target", "sot_p90"),
    ):
        if src_col in out.columns:
            out[p90_col] = _safe_per_90(out[src_col], mins)
        else:
            out[p90_col] = np.nan

    if "xg" in out.columns:
        xg = pd.to_numeric(out["xg"], errors="coerce")
        out["g_minus_xg"] = np.where(xg.notna() & goals.notna(), goals - xg, np.nan)
    else:
        out["g_minus_xg"] = np.nan

    return out


def available_seasons(df: pd.DataFrame) -> list[str]:
    """Return seasons sorted newest first."""
    if df.empty or "season" not in df.columns:
        return []
    return sorted(df["season"].dropna().astype(str).unique().tolist(), reverse=True)


def league_leaders(
    df: pd.DataFrame,
    leagues: str | Iterable[str] | None = None,
    season: str | None = None,
    position: str | Iterable[str] | None = None,
    min_minutes: int = 270,
    sort_by: str = "goals",
    top_n: int = 30,
) -> pd.DataFrame:
    """Return ranked player leaderboard with La Liga prioritized on ties."""
    if df.empty:
        return enrich_per_90(df)

    sub = df.copy()
    if season is None:
        seasons = available_seasons(sub)
        if seasons:
            season = seasons[0]
    if season is not None and "season" in sub.columns:
        sub = sub[sub["season"] == season]

    if leagues is not None:
        lg_list = [leagues] if isinstance(leagues, str) else list(leagues)
        if lg_list:
            sub = sub[sub["league"].isin(lg_list)]

    if position is not None:
        pos_list = [position] if isinstance(position, str) else list(position)
        pos_list = [p for p in pos_list if p and p != "All"]
        if pos_list:
            sub = sub[sub["position"].isin(pos_list)]

    if min_minutes is not None and min_minutes > 0:
        sub = sub[pd.to_numeric(sub["minutes"], errors="coerce").fillna(0) >= min_minutes]

    if sub.empty:
        empty = enrich_per_90(sub)
        empty.insert(0, "rank", pd.Series(dtype="int64"))
        return empty

    sub = enrich_per_90(sub)
    metric = sort_by if sort_by in sub.columns else "goals"

    sub = sub[pd.to_numeric(sub[metric], errors="coerce").notna()].copy()
    if sub.empty:
        sub.insert(0, "rank", pd.Series(dtype="int64"))
        return sub

    sub["_lg_rank"] = sub["league"].map(lambda x: _LEAGUE_RANK.get(x, 99))
    sub = (
        sub.sort_values(
            [metric, "_lg_rank", "goals_assists", "goals", "minutes", "player"],
            ascending=[False, True, False, False, True, True],
        )
        .drop(columns=["_lg_rank"])
        .head(top_n)
        .reset_index(drop=True)
    )
    sub.insert(0, "rank", range(1, len(sub) + 1))
    return sub


def club_squad_stats(
    df: pd.DataFrame,
    league: str,
    club: str,
    season: str | None = None,
) -> pd.DataFrame:
    """Return a club's squad stats for a season, sorted by G+A then minutes desc."""
    if df.empty:
        return enrich_per_90(df)

    sub = df[(df["league"] == league) & (df["club"] == club)].copy()
    if sub.empty:
        return enrich_per_90(sub)

    if season is None:
        seasons = available_seasons(sub)
        if seasons:
            season = seasons[0]
    if season is not None:
        sub = sub[sub["season"] == season].copy()

    sub = enrich_per_90(sub)
    if sub.empty:
        return sub

    return sub.sort_values(
        ["goals_assists", "goals", "minutes", "player"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)


def _as_dict(row: pd.Series | dict[str, Any]) -> dict[str, Any]:
    if isinstance(row, pd.Series):
        return row.to_dict()
    return dict(row)


def _percentile(pool_vals: pd.Series, val: float) -> float:
    clean = pd.to_numeric(pool_vals, errors="coerce").dropna()
    if clean.empty or pd.isna(val):
        return float("nan")
    return float((clean <= val).mean() * 100.0)


def compare_players(
    df: pd.DataFrame,
    player_a_row: pd.Series | dict[str, Any],
    player_b_row: pd.Series | dict[str, Any],
    min_minutes: int = 270,
) -> dict[str, Any]:
    """Compare two players and compute percentile radar metrics within their season pool.

    Returns a dict with:
      - 'table': DataFrame of raw & per-90 stats (Metric, Player A, Player B, Delta)
      - 'radar': DataFrame of per-90 metrics + 0-100 percentile ranks in the qualifying pool
      - 'pool_size': number of players in the percentile comparison pool
      - 'season': comparison season
    """
    a_raw = _as_dict(player_a_row)
    b_raw = _as_dict(player_b_row)

    pair_df = enrich_per_90(pd.DataFrame([a_raw, b_raw]))
    a = pair_df.iloc[0]
    b = pair_df.iloc[1]

    season = a.get("season") or b.get("season")
    pool = df.copy()
    if season and "season" in pool.columns:
        pool = pool[pool["season"] == season]
    if min_minutes > 0 and "minutes" in pool.columns:
        pool = pool[pd.to_numeric(pool["minutes"], errors="coerce").fillna(0) >= min_minutes]
    pool = enrich_per_90(pool)

    table_specs: list[tuple[str, str, bool]] = [
        ("Games", "games", False),
        ("Minutes", "minutes", False),
        ("Goals", "goals", False),
        ("Assists", "assists", False),
        ("Goals + Assists", "goals_assists", False),
        ("Non-Penalty Goals", "npg", False),
        ("Shots", "shots", False),
        ("Shots on Target", "shots_on_target", False),
        ("Key Passes", "key_passes", False),
        ("Goals / 90", "goals_p90", True),
        ("Assists / 90", "assists_p90", True),
        ("G+A / 90", "ga_p90", True),
        ("Shots / 90", "shots_p90", True),
        ("Key Passes / 90", "key_passes_p90", True),
        ("xG", "xg", True),
        ("xA", "xa", True),
        ("xG / 90", "xg_p90", True),
        ("xA / 90", "xa_p90", True),
        ("Goals - xG", "g_minus_xg", True),
        ("Yellow Cards", "yellow_cards", False),
        ("Red Cards", "red_cards", False),
    ]

    table_rows: list[dict[str, Any]] = []
    for label, col, is_float in table_specs:
        if col not in pair_df.columns:
            continue
        va = pd.to_numeric(a.get(col), errors="coerce")
        vb = pd.to_numeric(b.get(col), errors="coerce")
        if pd.isna(va) and pd.isna(vb):
            continue
        delta = (va - vb) if (pd.notna(va) and pd.notna(vb)) else np.nan
        table_rows.append({
            "Metric": label,
            "Player A": round(float(va), 2) if (is_float and pd.notna(va)) else (int(round(float(va))) if pd.notna(va) else np.nan),
            "Player B": round(float(vb), 2) if (is_float and pd.notna(vb)) else (int(round(float(vb))) if pd.notna(vb) else np.nan),
            "Delta": round(float(delta), 2) if (is_float and pd.notna(delta)) else (int(round(float(delta))) if pd.notna(delta) else np.nan),
        })

    candidate_radar: list[tuple[str, str]] = [
        ("goals_p90", "Goals / 90"),
        ("assists_p90", "Assists / 90"),
        ("ga_p90", "G+A / 90"),
        ("npg_p90", "Non-Pen G / 90"),
        ("shots_p90", "Shots / 90"),
        ("key_passes_p90", "Key Passes / 90"),
        ("xg_p90", "xG / 90"),
        ("xa_p90", "xA / 90"),
    ]
    radar_rows: list[dict[str, Any]] = []
    for col, label in candidate_radar:
        if col not in pair_df.columns or col not in pool.columns:
            continue
        va = pd.to_numeric(a.get(col), errors="coerce")
        vb = pd.to_numeric(b.get(col), errors="coerce")
        if pd.isna(va) or pd.isna(vb):
            continue
        if pool[col].dropna().empty:
            continue
        radar_rows.append({
            "metric": col,
            "label": label,
            "player_a_value": round(float(va), 2),
            "player_b_value": round(float(vb), 2),
            "player_a_pct": round(_percentile(pool[col], float(va)), 1),
            "player_b_pct": round(_percentile(pool[col], float(vb)), 1),
        })

    return {
        "table": pd.DataFrame(table_rows),
        "radar": pd.DataFrame(radar_rows),
        "pool_size": int(len(pool)),
        "season": season,
    }
