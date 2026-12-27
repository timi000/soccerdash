"""Cross-league financial efficiency metrics (transfer spend & revenue) for Soccerdash."""
from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from soccer_story.club_names import LEAGUE_ORDER, TRANSFER_COMPETITION_TO_LEAGUE, build_team_matcher

# Revenue data (Deloitte Football Money League) is only built for the top-5 leagues.
REVENUE_LEAGUES: list[str] = LEAGUE_ORDER[:5]
_LEAGUE_RANK: dict[str, int] = {lg: idx for idx, lg in enumerate(LEAGUE_ORDER)}


def _to_season_str(val: object) -> str:
    s = str(val).strip()
    if "-" in s:
        return s
    try:
        yr = int(float(s))
        return f"{yr}-{str(yr + 1)[-2:]}"
    except (TypeError, ValueError):
        return s


def transfer_efficiency(
    tables_df: pd.DataFrame,
    transfers_df: pd.DataFrame,
    leagues: Sequence[str] | None = None,
    seasons: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Compute points per EUR million of gross and net transfer spend across all covered leagues.

    Parameters
    ----------
    tables_df:
        DataFrame loaded from data/processed/league_tables.csv.
    transfers_df:
        DataFrame loaded from data/processed/transfer_totals.csv.
    leagues:
        Optional subset of leagues to include (e.g. ["La Liga", "Premier League"]).
    seasons:
        Optional subset of season strings to include (e.g. ["2024-25", "2023-24"]).

    Returns
    -------
    pd.DataFrame
        Joined club-season rows with spend_eur_m, income_eur_m, net_spend_eur_m,
        pts_per_m_gross_spend, pts_per_m_net_spend, gross_spend_m_per_pt,
        net_spend_m_per_pt, and ppg. Clubs with <= 0 gross or net spend receive
        NaN for the corresponding pts_per_m_* ratio.
    """
    out_cols = [
        "league",
        "season",
        "club",
        "position",
        "played",
        "pts",
        "ppg",
        "spend_eur_m",
        "income_eur_m",
        "net_spend_eur_m",
        "pts_per_m_gross_spend",
        "pts_per_m_net_spend",
        "gross_spend_m_per_pt",
        "net_spend_m_per_pt",
    ]
    if tables_df.empty or transfers_df.empty:
        return pd.DataFrame(columns=out_cols)

    lt = tables_df.copy()
    if leagues is not None:
        lt = lt[lt["league"].isin(leagues)]
    if seasons is not None:
        lt = lt[lt["season"].isin(seasons)]
    if lt.empty:
        return pd.DataFrame(columns=out_cols)

    tt = transfers_df.copy()
    if "league" not in tt.columns:
        tt["league"] = tt["competition"].map(TRANSFER_COMPETITION_TO_LEAGUE)
    tt = tt.dropna(subset=["league"]).copy()
    tt["season_str"] = tt["season"].map(_to_season_str)

    lt_keys = set(zip(lt["league"], lt["season"]))
    tt = tt[[(lg, s) in lt_keys for lg, s in zip(tt["league"], tt["season_str"])]].copy()
    if tt.empty:
        return pd.DataFrame(columns=out_cols)

    matchers: dict[tuple[str, str], object] = {}
    for (lg, s), grp in lt.groupby(["league", "season"], sort=False):
        matchers[(lg, s)] = build_team_matcher(grp["team"].unique())

    tt["club"] = [
        matchers[(lg, s)](club)
        for lg, s, club in zip(tt["league"], tt["season_str"], tt["club"])
    ]
    tt = tt.dropna(subset=["club"]).copy()
    if tt.empty:
        return pd.DataFrame(columns=out_cols)

    tt["expenditure_eur"] = pd.to_numeric(tt["expenditure_eur"], errors="coerce").fillna(0.0)
    tt["income_eur"] = pd.to_numeric(tt["income_eur"], errors="coerce").fillna(0.0)
    tt_agg = tt.groupby(["league", "season_str", "club"], as_index=False).agg(
        expenditure_eur=("expenditure_eur", "sum"),
        income_eur=("income_eur", "sum"),
    )

    joined = tt_agg.merge(
        lt,
        left_on=["league", "season_str", "club"],
        right_on=["league", "season", "team"],
        how="inner",
    )
    if joined.empty:
        return pd.DataFrame(columns=out_cols)

    joined["spend_eur_m"] = joined["expenditure_eur"] / 1e6
    joined["income_eur_m"] = joined["income_eur"] / 1e6
    joined["net_spend_eur_m"] = (joined["expenditure_eur"] - joined["income_eur"]) / 1e6
    joined["ppg"] = np.where(joined["played"] > 0, joined["pts"] / joined["played"], np.nan)

    # Cleanly assign NaN when spend <= 0 (or pts <= 0)
    joined["pts_per_m_gross_spend"] = np.where(
        joined["spend_eur_m"] > 0, joined["pts"] / joined["spend_eur_m"], np.nan
    )
    joined["pts_per_m_net_spend"] = np.where(
        joined["net_spend_eur_m"] > 0, joined["pts"] / joined["net_spend_eur_m"], np.nan
    )
    joined["gross_spend_m_per_pt"] = np.where(
        joined["pts"] > 0, joined["spend_eur_m"] / joined["pts"], np.nan
    )
    joined["net_spend_m_per_pt"] = np.where(
        joined["pts"] > 0, joined["net_spend_eur_m"] / joined["pts"], np.nan
    )

    joined["_lg_ord"] = joined["league"].map(lambda lg: _LEAGUE_RANK.get(str(lg), 99))
    joined = (
        joined.sort_values(["season", "_lg_ord", "position", "club"], ascending=[False, True, True, True])
        .drop(columns=["_lg_ord"])
        .reset_index(drop=True)
    )
    return joined[out_cols]


def revenue_efficiency(
    tables_df: pd.DataFrame,
    europe_rev_df: pd.DataFrame,
    laliga_fin_df: pd.DataFrame | None = None,
    leagues: Sequence[str] | None = None,
    seasons: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Compute points per EUR 100M revenue and EUR M revenue per point across top-5 leagues.

    Uses club_revenues_europe.csv (Deloitte Football Money League) as the primary
    cross-league source. When laliga_fin_df (data/processed/laliga_finances.csv)
    is supplied, Primera clubs not already covered by Deloitte for that season
    are supplemented from published La Liga annual accounts (converting EUR thousands
    to EUR millions), with source and notes preserved per row.
    """
    out_cols = [
        "league",
        "season",
        "club",
        "position",
        "played",
        "pts",
        "ppg",
        "revenue_eur_m",
        "pts_per_100m_rev",
        "rev_m_per_pt",
        "source",
        "notes",
    ]
    if tables_df.empty or (europe_rev_df.empty and (laliga_fin_df is None or laliga_fin_df.empty)):
        return pd.DataFrame(columns=out_cols)

    lt = tables_df.copy()
    if leagues is not None:
        lt = lt[lt["league"].isin(leagues)]
    if seasons is not None:
        lt = lt[lt["season"].isin(seasons)]
    if lt.empty:
        return pd.DataFrame(columns=out_cols)

    rev_parts: list[pd.DataFrame] = []
    if not europe_rev_df.empty:
        er = europe_rev_df[["season", "league", "club", "revenue_eur_m", "source", "notes"]].copy()
        er["revenue_eur_m"] = pd.to_numeric(er["revenue_eur_m"], errors="coerce")
        er = er.dropna(subset=["revenue_eur_m"])
        er["_priority"] = 0
        rev_parts.append(er)

    if laliga_fin_df is not None and not laliga_fin_df.empty:
        lf = laliga_fin_df.copy()
        if "division" in lf.columns:
            lf = lf[lf["division"] == "Primera"].copy()
        lf["revenue"] = pd.to_numeric(lf["revenue"], errors="coerce")
        lf = lf.dropna(subset=["revenue"])
        if not lf.empty:
            # Canonicalize La Liga club names against league_tables.csv
            ll_lt = tables_df[tables_df["league"] == "La Liga"]
            season_matchers = {
                s: build_team_matcher(g["team"].unique())
                for s, g in ll_lt.groupby("season", sort=False)
            }
            fallback_matcher = build_team_matcher(ll_lt["team"].unique())

            mapped_clubs = []
            for s, c in zip(lf["season"], lf["club"]):
                m = season_matchers.get(s)
                canon = m(c) if m is not None else None
                if canon is None:
                    canon = fallback_matcher(c)
                mapped_clubs.append(canon)

            lf["club"] = mapped_clubs
            lf = lf.dropna(subset=["club"]).copy()
            lf["league"] = "La Liga"
            lf["revenue_eur_m"] = (lf["revenue"] / 1000.0).round(2)
            lf["source"] = "La Liga annual accounts (laliga_finances.csv)"
            lf["notes"] = "Supplemented from club annual accounts (Primera Division; EUR thousands -> EUR millions)"
            lf["_priority"] = 1
            rev_parts.append(lf[["season", "league", "club", "revenue_eur_m", "source", "notes", "_priority"]])

    if not rev_parts:
        return pd.DataFrame(columns=out_cols)

    rev_all = pd.concat(rev_parts, ignore_index=True)
    # Prefer Deloitte Money League (_priority=0) when both sources have the same club-season
    rev_all = (
        rev_all.sort_values("_priority")
        .drop_duplicates(subset=["season", "league", "club"], keep="first")
        .drop(columns=["_priority"])
    )

    joined = rev_all.merge(
        lt,
        left_on=["league", "season", "club"],
        right_on=["league", "season", "team"],
        how="inner",
    )
    if joined.empty:
        return pd.DataFrame(columns=out_cols)

    joined["ppg"] = np.where(joined["played"] > 0, joined["pts"] / joined["played"], np.nan)
    joined["pts_per_100m_rev"] = np.where(
        joined["revenue_eur_m"] > 0, joined["pts"] / (joined["revenue_eur_m"] / 100.0), np.nan
    )
    joined["rev_m_per_pt"] = np.where(
        joined["pts"] > 0, joined["revenue_eur_m"] / joined["pts"], np.nan
    )

    joined["_lg_ord"] = joined["league"].map(lambda lg: _LEAGUE_RANK.get(str(lg), 99))
    joined = (
        joined.sort_values(
            ["season", "_lg_ord", "pts_per_100m_rev", "club"],
            ascending=[False, True, False, True],
        )
        .drop(columns=["_lg_ord"])
        .reset_index(drop=True)
    )
    return joined[out_cols]
