"""Pure data helpers for the Overview live matchweek hub."""
from __future__ import annotations

import pandas as pd

from soccer_story import entertainment as ent
from soccer_story import matchday_tables as mdt
from soccer_story import most_improved as mi
from soccer_story.club_names import sort_leagues as _sort_leagues

# Number of clubs in the relegation zone for leagues that differ from the default of three.
RELEGATION_SLOTS = {"Brasileirão Série A": 4}


def upcoming_matchday_fixtures(
    fixtures: pd.DataFrame,
    matches: pd.DataFrame,
    season: str = "2026-27",
) -> dict[str, pd.DataFrame]:
    """Return the next upcoming matchday fixtures per league (La Liga first)."""
    if fixtures is None or fixtures.empty:
        return {}

    fx = fixtures[fixtures["season"].astype(str) == season].copy()
    if fx.empty:
        return {}
    fx["date_dt"] = pd.to_datetime(fx["date"], errors="coerce")

    m_cur = matches[matches["season"].astype(str) == season].copy()
    m_cur["date_dt"] = pd.to_datetime(m_cur["date"], errors="coerce")

    result: dict[str, pd.DataFrame] = {}
    for lg in _sort_leagues(fx["league"].dropna().unique().tolist()):
        lg_fx = fx[fx["league"] == lg].copy()
        lg_m = m_cur[m_cur["league"] == lg]
        played_pairs = set(zip(lg_m["home"], lg_m["away"]))
        unplayed = lg_fx[
            ~lg_fx.apply(lambda r: (r["home_team"], r["away_team"]) in played_pairs, axis=1)
        ].copy()
        if unplayed.empty:
            continue

        latest_played = lg_m["date_dt"].max() if not lg_m.empty else pd.NaT
        future = unplayed[unplayed["date_dt"] >= latest_played] if pd.notna(latest_played) else unplayed
        pool = future if not future.empty else unplayed
        pool = pool.sort_values(["date_dt", "matchday", "home_team"])
        next_md = int(pool.iloc[0]["matchday"])
        md_games = unplayed[unplayed["matchday"] == next_md].sort_values(["date_dt", "home_team"])
        result[lg] = md_games[["matchday", "date", "home_team", "away_team"]].reset_index(drop=True)
    return result


def biggest_movers_snapshot(
    matches: pd.DataFrame,
    official_fixtures: pd.DataFrame | None = None,
    season: str = "2026-27",
    top_n: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Return (top_risers, top_fallers, matchday) across all leagues for season vs prior season."""
    leagues = _sort_leagues(matches["league"].dropna().unique().tolist())
    max_mds = [
        mdt.max_matchday(matches, lg, season, official_fixtures)
        for lg in leagues
        if not matches[(matches["league"] == lg) & (matches["season"] == season)].empty
    ]
    md = min(max_mds) if max_mds else 0
    if md == 0:
        empty = pd.DataFrame()
        return empty, empty, 0

    compared, _ = mi.same_matchday_yoy(
        matches, None, season, md, official_fixtures=official_fixtures
    )
    if compared.empty:
        return compared, compared, md

    risers = compared.head(top_n).reset_index(drop=True)
    fallers = compared.tail(top_n).sort_values(["delta_pts", "delta_gd"], ascending=[True, True]).reset_index(drop=True)
    return risers, fallers, md


def tightest_races_snapshot(
    tables: pd.DataFrame,
    matches: pd.DataFrame,
    pbm: pd.DataFrame,
    season: str = "2026-27",
) -> dict:
    """Compute title & relegation gaps plus 2026-27 Entertainment Index across all leagues.

    Leagues whose season is already complete stay in races_df but are skipped for the
    "right now" headline races while other leagues are still in progress.
    """
    cur = tables[tables["season"].astype(str) == season].copy()
    leagues = _sort_leagues(cur["league"].dropna().unique().tolist())

    # Score 2026-27 Entertainment Index against the full historical pool (1995-96+)
    ent_scores: dict[str, float] = {}
    try:
        raw = ent.compute_raw_factors(matches, tables, pbm, last_n_matchdays=12, completed_only=False)
        raw_modern = raw[raw["season"] >= "1995-96"].copy()
        scored = ent.score_entertainment(raw_modern if not raw_modern.empty else raw)
        s_cur = scored[scored["season"].astype(str) == season]
        for _, r in s_cur.iterrows():
            ent_scores[str(r["league"])] = round(float(r["entertainment_index"]), 1)
    except Exception:
        ent_scores = {}

    rows = []
    completed: list[str] = []
    for lg in leagues:
        sub = cur[cur["league"] == lg].sort_values("position").reset_index(drop=True)
        if len(sub) < 2:
            continue
        n_teams = len(sub)
        r1, r2 = sub.iloc[0], sub.iloc[1]
        title_gap = int(r1["pts"]) - int(r2["pts"])

        safe_pos = 17 if n_teams >= 20 else max(n_teams - 3, 2)
        if lg in RELEGATION_SLOTS:
            safe_pos = max(n_teams - RELEGATION_SLOTS[lg], 2)
        if "played" in sub.columns and int(sub["played"].min()) >= 2 * (n_teams - 1):
            completed.append(lg)
        rel_pos = safe_pos + 1
        safe_row = sub[sub["position"] == safe_pos]
        rel_row = sub[sub["position"] == rel_pos]
        if not safe_row.empty and not rel_row.empty:
            sr, rr = safe_row.iloc[0], rel_row.iloc[0]
            rel_gap = int(sr["pts"]) - int(rr["pts"])
            rel_label = f"#{safe_pos} {sr['team']} ({int(sr['pts'])}) vs #{rel_pos} {rr['team']} ({int(rr['pts'])})"
        else:
            rel_gap = None
            rel_label = "–"

        rows.append({
            "League": lg,
            "Leader": f"{r1['team']} ({int(r1['pts'])} pts)",
            "2nd": f"{r2['team']} ({int(r2['pts'])} pts)",
            "Title Gap": title_gap,
            "Relegation Cutoff": rel_label,
            "Relegation Gap": rel_gap,
            "Entertainment (0–100)": ent_scores.get(lg),
        })

    races_df = pd.DataFrame(rows)
    tightest_title = None
    tightest_relegation = None
    most_entertaining = None
    if not races_df.empty:
        live = races_df[~races_df["League"].isin(completed)]
        if live.empty:
            live = races_df
        tightest_title = live.sort_values("Title Gap", kind="stable").iloc[0].to_dict()
        rel_valid = live.dropna(subset=["Relegation Gap"])
        if not rel_valid.empty:
            tightest_relegation = rel_valid.sort_values("Relegation Gap", kind="stable").iloc[0].to_dict()
        ent_valid = races_df.dropna(subset=["Entertainment (0–100)"])
        if not ent_valid.empty:
            most_entertaining = ent_valid.sort_values("Entertainment (0–100)", ascending=False).iloc[0].to_dict()

    return {
        "races_df": races_df,
        "tightest_title": tightest_title,
        "tightest_relegation": tightest_relegation,
        "most_entertaining": most_entertaining,
        "completed_leagues": completed,
    }
