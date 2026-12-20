"""Impact of transfer spending on league points won and league titles."""
from __future__ import annotations

import numpy as np
import pandas as pd

from soccer_story.club_names import TRANSFER_COMPETITION_TO_LEAGUE, build_team_matcher


def join_transfers_and_tables(
    transfer_totals: pd.DataFrame,
    league_tables: pd.DataFrame,
    completed_only: bool = True,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Join top-5 league transfer spending with league_tables.csv and add rolling 3-year metrics.

    Returns (joined_df, match_stats) where match_stats reports total transfer rows in
    overlapping league-seasons and how many matched cleanly.
    """
    tt = transfer_totals[transfer_totals["competition"].isin(TRANSFER_COMPETITION_TO_LEAGUE)].copy()
    tt["league"] = tt["competition"].map(TRANSFER_COMPETITION_TO_LEAGUE)
    tt["season_str"] = tt["season"].apply(lambda y: f"{int(y)}-{str(int(y) + 1)[-2:]}")
    tt["expenditure_eur"] = tt["expenditure_eur"].fillna(0.0)
    tt["income_eur"] = tt["income_eur"].fillna(0.0)
    tt["net_spend_eur"] = tt["expenditure_eur"] - tt["income_eur"]

    lt = league_tables.copy()
    if completed_only:
        season_stats = lt.groupby(["league", "season"]).agg(
            n_teams=("team", "nunique"), max_played=("played", "max")
        )
        full_idx = season_stats[
            season_stats["max_played"] >= 0.6 * (2 * (season_stats["n_teams"] - 1))
        ].index
        lt = lt.set_index(["league", "season"]).loc[lt.set_index(["league", "season"]).index.isin(full_idx)].reset_index()

    lt_keys = set(zip(lt["league"], lt["season"]))
    tt_overlap = tt[[(lg, s) in lt_keys for lg, s in zip(tt["league"], tt["season_str"])]].copy()

    mapped_teams: list[str | None] = []
    matchers: dict[tuple[str, str], object] = {}
    for (lg, s), g in lt.groupby(["league", "season"], sort=False):
        matchers[(lg, s)] = build_team_matcher(g["team"].unique())

    for lg, s, club in zip(tt_overlap["league"], tt_overlap["season_str"], tt_overlap["club"]):
        m = matchers[(lg, s)]
        mapped_teams.append(m(club))

    tt_overlap["team"] = mapped_teams
    total_rows = len(tt_overlap)
    matched_rows = int(tt_overlap["team"].notna().sum())

    matched = tt_overlap.dropna(subset=["team"]).copy()
    # Aggregate in case any duplicate club rows exist for the same league-season
    matched = matched.groupby(["league", "season_str", "season", "team"], as_index=False).agg(
        expenditure_eur=("expenditure_eur", "sum"),
        income_eur=("income_eur", "sum"),
        net_spend_eur=("net_spend_eur", "sum"),
        arrivals=("arrivals", "sum"),
        departures=("departures", "sum"),
    )

    joined = matched.merge(
        lt,
        left_on=["league", "season_str", "team"],
        right_on=["league", "season", "team"],
        suffixes=("_year", ""),
    )
    joined["spend_m"] = joined["expenditure_eur"] / 1e6
    joined["income_m"] = joined["income_eur"] / 1e6
    joined["net_spend_m"] = joined["net_spend_eur"] / 1e6
    joined["is_champion"] = joined["position"] == 1
    joined["ppg"] = (joined["pts"] / joined["played"].where(joined["played"] > 0)).fillna(0.0)

    # Within-league-season spending ranks (1 = highest spender)
    joined["spend_rank"] = joined.groupby(["league", "season"])["expenditure_eur"].rank(
        ascending=False, method="min"
    ).astype(int)
    joined["net_spend_rank"] = joined.groupby(["league", "season"])["net_spend_eur"].rank(
        ascending=False, method="min"
    ).astype(int)

    # 3-year rolling gross & net spend per (league, team) across consecutive seasons
    joined = joined.sort_values(["league", "team", "season_year"]).reset_index(drop=True)
    joined["rolling_3y_spend_m"] = (
        joined.groupby(["league", "team"])["spend_m"].transform(lambda s: s.rolling(3, min_periods=1).sum())
    )
    joined["rolling_3y_net_m"] = (
        joined.groupby(["league", "team"])["net_spend_m"].transform(lambda s: s.rolling(3, min_periods=1).sum())
    )
    joined["rolling_3y_spend_rank"] = joined.groupby(["league", "season"])["rolling_3y_spend_m"].rank(
        ascending=False, method="min"
    ).astype(int)

    stats = {
        "total_transfer_rows": total_rows,
        "matched_rows": matched_rows,
        "unmatched_rows": total_rows - matched_rows,
    }
    return joined, stats


def regression_summary(df: pd.DataFrame, x_col: str, y_col: str = "pts") -> dict[str, float]:
    """Compute OLS slope/intercept, R², Pearson r, and Spearman rho (pure numpy/pandas)."""
    sub = df[[x_col, y_col]].dropna()
    n = len(sub)
    if n < 3 or sub[x_col].nunique() < 2:
        return {"n": n, "slope": np.nan, "intercept": np.nan, "pearson_r": np.nan, "spearman_rho": np.nan, "r2": np.nan}
    x = sub[x_col].to_numpy(dtype=float)
    y = sub[y_col].to_numpy(dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    pearson_r = float(sub[x_col].corr(sub[y_col], method="pearson"))
    spearman_rho = float(sub[x_col].rank().corr(sub[y_col].rank(), method="pearson"))
    r2 = pearson_r ** 2
    return {
        "n": int(n),
        "slope": float(slope),
        "intercept": float(intercept),
        "pearson_r": pearson_r,
        "spearman_rho": spearman_rho,
        "r2": float(r2),
    }


def add_expected_points(df: pd.DataFrame, x_col: str = "spend_m", y_col: str = "pts") -> pd.DataFrame:
    """Attach OLS expected points and residual (overperformance) to df."""
    reg = regression_summary(df, x_col, y_col)
    out = df.copy()
    if np.isnan(reg["slope"]):
        out["expected_pts"] = np.nan
        out["pts_over_expected"] = np.nan
    else:
        out["expected_pts"] = (reg["intercept"] + reg["slope"] * out[x_col]).round(1)
        out["pts_over_expected"] = (out[y_col] - out["expected_pts"]).round(1)
    return out


def title_rate_by_spend_bucket(df: pd.DataFrame, rank_col: str = "spend_rank") -> pd.DataFrame:
    """Summarize title share and win probability by within-league spending rank bucket."""
    if df.empty:
        return pd.DataFrame(columns=["bucket", "club_seasons", "titles", "win_rate_pct", "share_of_titles_pct"])

    def _bucket(r: int) -> str:
        if r == 1:
            return "#1 Spender"
        if r <= 3:
            return "2nd–3rd Spender"
        if r <= 6:
            return "4th–6th Spender"
        return "7th+ Spender"

    order = ["#1 Spender", "2nd–3rd Spender", "4th–6th Spender", "7th+ Spender"]
    tmp = df.copy()
    tmp["bucket"] = tmp[rank_col].map(_bucket)
    agg = tmp.groupby("bucket", as_index=False).agg(
        club_seasons=("is_champion", "size"),
        titles=("is_champion", "sum"),
    )
    total_titles = int(agg["titles"].sum())
    agg["win_rate_pct"] = (agg["titles"] / agg["club_seasons"] * 100.0).round(1)
    agg["share_of_titles_pct"] = (
        (agg["titles"] / total_titles * 100.0).round(1) if total_titles > 0 else 0.0
    )
    agg["bucket"] = pd.Categorical(agg["bucket"], categories=order, ordered=True)
    return agg.sort_values("bucket").reset_index(drop=True)
