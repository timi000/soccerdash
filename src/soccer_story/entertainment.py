"""Fine-tuned 12-factor Entertainment Index for top-5 European leagues."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class FactorSpec:
    key: str
    label: str
    higher_is_better: bool
    unit: str
    description: str
    matchday_windowed: bool = False


FACTORS: list[FactorSpec] = [
    FactorSpec(
        key="goals_per_game",
        label="Goals per game",
        higher_is_better=True,
        unit="goals",
        description="Average total goals scored per match across the season.",
    ),
    FactorSpec(
        key="avg_position_change",
        label="Avg position change",
        higher_is_better=True,
        unit="% teams/MD",
        description="Average percentage of clubs changing table position from one matchday to the next (in the selected matchday window).",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="title_race_gap",
        label="Title race (1st–2nd)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 1st and 2nd across the selected matchday window. Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="top5_gap",
        label="Top-5 closeness (1st–5th)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 1st and 5th across the selected matchday window. Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="ucl_race_gap",
        label="UCL race (4th–6th)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 4th and 6th across the selected matchday window. Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="euro_drama_gap",
        label="European drama (4th–10th)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 4th and 10th across the selected matchday window. Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="relegation_race_gap",
        label="Relegation race (19th–17th)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 17th and 19th (15th vs 17th in 18-team leagues; N-3 vs N-1 generally). Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="relegation_tightness_gap",
        label="Relegation tightness (18th–13th)",
        higher_is_better=False,
        unit="pts",
        description="Average points gap between 13th and 18th (11th vs 16th in 18-team leagues; N-7 vs N-2 generally). Smaller gap = more entertaining.",
        matchday_windowed=True,
    ),
    FactorSpec(
        key="big_win_rate",
        label="Big win index (3+ goals)",
        higher_is_better=False,
        unit="%",
        description="Share of matches decided by 3+ goals. Fewer lopsided wins = more entertaining by default.",
    ),
    FactorSpec(
        key="blowout_rate",
        label="Blowout index (5+ goals)",
        higher_is_better=False,
        unit="%",
        description="Share of matches decided by 5+ goals. Fewer blowouts = more entertaining by default.",
    ),
    FactorSpec(
        key="mid_table_strength",
        label="Mid-table strength vs top 5",
        higher_is_better=True,
        unit="PPG",
        description="Points per game earned by ranks 9–13 vs top 5 (ranks 7–11 for 18-team leagues; N-11..N-7 generally).",
    ),
    FactorSpec(
        key="bottom_strength",
        label="Bottom teams strength vs top 5",
        higher_is_better=True,
        unit="PPG",
        description="Points per game earned by ranks 14–18 vs top 5 (ranks 12–16 for 18-team leagues; N-6..N-2 generally).",
    ),
]

FACTOR_MAP: dict[str, FactorSpec] = {f.key: f for f in FACTORS}
DEFAULT_WEIGHTS: dict[str, float] = {f.key: 1.0 for f in FACTORS}
DEFAULT_DIRECTIONS: dict[str, bool] = {f.key: f.higher_is_better for f in FACTORS}


def _compute_season_matchday_metrics(
    pbm_season: pd.DataFrame, last_n_matchdays: int | None = 12
) -> dict[str, float]:
    """Compute factors 2–8 from points_by_matchday rows for a single (league, season)."""
    if pbm_season.empty:
        return {}
    # Determine number of teams and complete matchdays
    team_counts = pbm_season.groupby("matchday")["team"].nunique()
    n_teams = int(team_counts.max())
    if n_teams < 10:
        return {}
    # Keep matchdays where at least 80% of teams have played (handles minor anomalies)
    valid_mds = sorted(team_counts[team_counts >= int(0.8 * n_teams)].index.tolist())
    if len(valid_mds) < 2:
        return {}

    if last_n_matchdays is not None and last_n_matchdays > 0:
        window_mds = valid_mds[-last_n_matchdays:]
    else:
        # Full season skipping opening 4 matchdays so gaps are meaningful
        window_mds = [m for m in valid_mds if m >= 5] or valid_mds

    # Also include the matchday immediately before window_mds[0] so position changes on window_mds[0] are measured
    first_idx = valid_mds.index(window_mds[0])
    needed_mds = valid_mds[max(0, first_idx - 1):]
    sub = pbm_season[pbm_season["matchday"].isin(needed_mds)].sort_values(
        ["matchday", "pts", "gd", "gf", "team"],
        ascending=[True, False, False, False, True],
    )

    ranks_by_md: dict[int, dict[str, int]] = {}
    pts_by_md: dict[int, np.ndarray] = {}
    for md, grp in sub.groupby("matchday", sort=True):
        teams_arr = grp["team"].to_numpy()
        pts_arr = grp["pts"].to_numpy(dtype=float)
        ranks_by_md[int(md)] = {t: i + 1 for i, t in enumerate(teams_arr)}
        pts_by_md[int(md)] = pts_arr

    title_gaps: list[float] = []
    top5_gaps: list[float] = []
    ucl_gaps: list[float] = []
    euro_gaps: list[float] = []
    rel_race_gaps: list[float] = []
    rel_tight_gaps: list[float] = []
    pos_change_pcts: list[float] = []

    for md in window_mds:
        arr = pts_by_md.get(md)
        if arr is None or len(arr) < 10:
            continue
        n = len(arr)
        title_gaps.append(float(arr[0] - arr[1]))
        top5_gaps.append(float(arr[0] - arr[4]))
        ucl_gaps.append(float(arr[3] - arr[5]))
        euro_gaps.append(float(arr[3] - arr[9]))
        # 20 teams -> 17th (idx 16) vs 19th (idx 18); 18 teams -> 15th (idx 14) vs 17th (idx 16)
        rel_race_gaps.append(float(arr[n - 4] - arr[n - 2]))
        # 20 teams -> 13th (idx 12) vs 18th (idx 17); 18 teams -> 11th (idx 10) vs 16th (idx 15)
        if n >= 8:
            rel_tight_gaps.append(float(arr[n - 8] - arr[n - 3]))

    # Position changes across consecutive matchdays in the window
    for i, md in enumerate(window_mds):
        prev_md = needed_mds[needed_mds.index(md) - 1] if needed_mds.index(md) > 0 else None
        if prev_md is None:
            continue
        cur_r = ranks_by_md.get(md, {})
        prv_r = ranks_by_md.get(prev_md, {})
        common = set(cur_r).intersection(prv_r)
        if common:
            changed = sum(1 for t in common if cur_r[t] != prv_r[t])
            pos_change_pcts.append(changed / len(common) * 100.0)

    return {
        "n_teams": n_teams,
        "max_matchday": int(valid_mds[-1]),
        "window_matchdays": len(window_mds),
        "avg_position_change": float(np.mean(pos_change_pcts)) if pos_change_pcts else np.nan,
        "title_race_gap": float(np.mean(title_gaps)) if title_gaps else np.nan,
        "top5_gap": float(np.mean(top5_gaps)) if top5_gaps else np.nan,
        "ucl_race_gap": float(np.mean(ucl_gaps)) if ucl_gaps else np.nan,
        "euro_drama_gap": float(np.mean(euro_gaps)) if euro_gaps else np.nan,
        "relegation_race_gap": float(np.mean(rel_race_gaps)) if rel_race_gaps else np.nan,
        "relegation_tightness_gap": float(np.mean(rel_tight_gaps)) if rel_tight_gaps else np.nan,
    }


def compute_raw_factors(
    matches: pd.DataFrame,
    league_tables: pd.DataFrame,
    points_by_matchday: pd.DataFrame,
    last_n_matchdays: int | None = 12,
    completed_only: bool = True,
) -> pd.DataFrame:
    """Compute all 12 raw Entertainment Index factors for every (league, season)."""
    # Pre-group league tables for fast rank lookup & completion check
    lt_groups = {k: g for k, g in league_tables.groupby(["league", "season"], sort=False)}
    pbm_groups = {k: g for k, g in points_by_matchday.groupby(["league", "season"], sort=False)}

    rows: list[dict[str, object]] = []
    for (league, season), m_grp in matches.groupby(["league", "season"], sort=True):
        lt_grp = lt_groups.get((league, season))
        pbm_grp = pbm_groups.get((league, season))
        if lt_grp is None or pbm_grp is None or len(lt_grp) < 10:
            continue

        n_teams = int(lt_grp["team"].nunique())
        max_played = int(lt_grp["played"].max())
        expected_games = 2 * (n_teams - 1)
        is_completed = max_played >= int(0.6 * expected_games)
        if completed_only and not is_completed:
            continue

        hg = m_grp["home_goals"].to_numpy(dtype=float)
        ag = m_grp["away_goals"].to_numpy(dtype=float)
        n_matches = len(hg)
        if n_matches == 0:
            continue

        margins = np.abs(hg - ag)
        gpg = float(np.mean(hg + ag))
        big_win_rate = float(np.mean(margins >= 3) * 100.0)
        blowout_rate = float(np.mean(margins >= 5) * 100.0)

        # Rank buckets for factors 11 and 12
        pos_map = dict(zip(lt_grp["team"], lt_grp["position"]))
        top5 = {t for t, p in pos_map.items() if 1 <= p <= 5}
        # Exact formula: N=20 -> 9..13 & 14..18; N=18 -> 7..11 & 12..16
        mid_lo, mid_hi = max(6, n_teams - 11), max(6, n_teams - 7)
        bot_lo, bot_hi = max(6, n_teams - 6), max(6, n_teams - 2)
        mid_teams = {t for t, p in pos_map.items() if mid_lo <= p <= mid_hi}
        bot_teams = {t for t, p in pos_map.items() if bot_lo <= p <= bot_hi}

        mid_pts, mid_g = 0, 0
        bot_pts, bot_g = 0, 0
        for h, a, h_g, a_g in zip(m_grp["home"], m_grp["away"], hg, ag):
            if h in mid_teams and a in top5:
                mid_g += 1
                mid_pts += 3 if h_g > a_g else (1 if h_g == a_g else 0)
            elif a in mid_teams and h in top5:
                mid_g += 1
                mid_pts += 3 if a_g > h_g else (1 if a_g == h_g else 0)

            if h in bot_teams and a in top5:
                bot_g += 1
                bot_pts += 3 if h_g > a_g else (1 if h_g == a_g else 0)
            elif a in bot_teams and h in top5:
                bot_g += 1
                bot_pts += 3 if a_g > h_g else (1 if a_g == h_g else 0)

        md_metrics = _compute_season_matchday_metrics(pbm_grp, last_n_matchdays=last_n_matchdays)
        if not md_metrics:
            continue

        row: dict[str, object] = {
            "league": league,
            "season": season,
            "season_key": f"{league} {season}",
            "n_teams": n_teams,
            "matches": n_matches,
            "is_completed": is_completed,
            "goals_per_game": gpg,
            "big_win_rate": big_win_rate,
            "blowout_rate": blowout_rate,
            "mid_table_strength": (mid_pts / mid_g) if mid_g > 0 else np.nan,
            "bottom_strength": (bot_pts / bot_g) if bot_g > 0 else np.nan,
        }
        row.update(md_metrics)
        rows.append(row)

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(["season", "league"]).reset_index(drop=True)


def score_entertainment(
    raw_df: pd.DataFrame,
    weights: dict[str, float] | None = None,
    directions: dict[str, bool] | None = None,
) -> pd.DataFrame:
    """Normalize each of the 12 factors to 0–100 across raw_df and compute weighted Entertainment Index."""
    if raw_df.empty:
        return raw_df.copy()

    w_map = {f.key: float((weights or DEFAULT_WEIGHTS).get(f.key, 1.0)) for f in FACTORS}
    d_map = {f.key: bool((directions or DEFAULT_DIRECTIONS).get(f.key, f.higher_is_better)) for f in FACTORS}

    df = raw_df.copy()
    score_cols: list[str] = []
    for f in FACTORS:
        col = f.key
        scol = f"score_{col}"
        score_cols.append(scol)
        vals = df[col].astype(float)
        vmin, vmax = vals.min(skipna=True), vals.max(skipna=True)
        if pd.isna(vmin) or pd.isna(vmax) or vmax == vmin:
            df[scol] = 50.0
        else:
            norm = (vals - vmin) / (vmax - vmin)
            if not d_map[col]:
                norm = 1.0 - norm
            df[scol] = (norm * 100.0).clip(0.0, 100.0)

    total_w = sum(max(0.0, w_map[f.key]) for f in FACTORS)
    if total_w <= 0:
        df["entertainment_index"] = 50.0
    else:
        num = np.zeros(len(df), dtype=float)
        den = np.zeros(len(df), dtype=float)
        for f in FACTORS:
            w = max(0.0, w_map[f.key])
            if w == 0:
                continue
            s = df[f"score_{f.key}"].to_numpy(dtype=float)
            valid = ~np.isnan(s)
            num[valid] += w * s[valid]
            den[valid] += w
        df["entertainment_index"] = np.where(den > 0, num / den, np.nan)

    df["entertainment_index"] = df["entertainment_index"].round(2)
    df = df.sort_values("entertainment_index", ascending=False).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))
    return df
