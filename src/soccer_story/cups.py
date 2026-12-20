"""UEFA Champions League & domestic cup match helpers for Soccerdash."""
from __future__ import annotations

import pandas as pd

# Standard competition ordering (UEFA Champions League, then La Liga / Spain first)
COMPETITION_ORDER: list[str] = [
    "UEFA Champions League",
    "Copa del Rey",
    "FA Cup",
    "Coppa Italia",
    "DFB-Pokal",
    "Coupe de France",
]

_COMP_RANK: dict[str, int] = {name: idx for idx, name in enumerate(COMPETITION_ORDER)}

# Progression order for identifying a club's latest (furthest) round reached
_ROUND_RANK: dict[str, int] = {
    "Preliminary Round": 1,
    "Qualifying Round": 2,
    "First Round": 3,
    "Second Round": 4,
    "Third Round": 5,
    "Fourth Round": 6,
    "Fifth Round": 7,
    "Sixth Round": 8,
    "Seventh Round": 9,
    "Eighth Round": 10,
    "League Phase": 11,
    "Round of 64": 12,
    "Knockout Round Playoffs": 13,
    "Round of 32": 14,
    "Round of 16": 15,
    "Quarterfinals": 16,
    "Semifinals": 17,
    "Final": 18,
}


def club_cup_matches(
    cup_df: pd.DataFrame,
    club_name: str,
    competition: str | None = None,
    season: str | None = None,
) -> pd.DataFrame:
    """Return all cup matches (completed and scheduled) involving club_name.

    Parameters
    ----------
    cup_df:
        DataFrame loaded from data/processed/cup_matches.csv.
    club_name:
        Canonical club name (matching matches.csv).
    competition:
        Optional competition filter (e.g. "UEFA Champions League" or "Copa del Rey").
    season:
        Optional season filter (e.g. "2026-27").

    Returns
    -------
    pd.DataFrame
        Matching rows sorted by date descending, enriched with venue,
        opponent, goals_for, goals_against, and result.
    """
    cols = [
        "competition",
        "country",
        "season",
        "date",
        "round",
        "home",
        "away",
        "home_goals",
        "away_goals",
        "status",
        "source",
        "venue",
        "opponent",
        "goals_for",
        "goals_against",
        "result",
    ]
    if cup_df.empty or not club_name:
        return pd.DataFrame(columns=cols)

    mask = (cup_df["home"] == club_name) | (cup_df["away"] == club_name)
    if competition is not None:
        mask &= cup_df["competition"] == competition
    if season is not None:
        mask &= cup_df["season"] == season

    sub = cup_df.loc[mask].copy()
    if sub.empty:
        return pd.DataFrame(columns=cols)

    is_home = sub["home"] == club_name
    sub["venue"] = is_home.map({True: "Home", False: "Away"})
    sub["opponent"] = sub["away"].where(is_home, sub["home"])
    sub["goals_for"] = sub["home_goals"].where(is_home, sub["away_goals"])
    sub["goals_against"] = sub["away_goals"].where(is_home, sub["home_goals"])

    def _res(row: pd.Series) -> str:
        if row["status"] != "completed" or pd.isna(row["goals_for"]) or pd.isna(row["goals_against"]):
            return ""
        gf, ga = int(row["goals_for"]), int(row["goals_against"])
        if gf > ga:
            return "W"
        if gf < ga:
            return "L"
        return "D"

    sub["result"] = sub.apply(_res, axis=1)
    sub = sub.sort_values(["date", "competition", "home", "away"], ascending=[False, True, True, True])
    return sub.reset_index(drop=True)


def club_cup_summary(
    cup_df: pd.DataFrame,
    club_name: str,
    season: str | None = None,
) -> pd.DataFrame:
    """Summarize a club's cup record per competition (and season).

    Returns columns: competition, country, season, played, w, d, l, gf, ga, gd,
    upcoming, latest_round. Ordered by season descending, then COMPETITION_ORDER.
    """
    out_cols = [
        "competition",
        "country",
        "season",
        "played",
        "w",
        "d",
        "l",
        "gf",
        "ga",
        "gd",
        "upcoming",
        "latest_round",
    ]
    matches = club_cup_matches(cup_df, club_name, season=season)
    if matches.empty:
        return pd.DataFrame(columns=out_cols)

    records: list[dict] = []
    for (comp, seas), grp in matches.groupby(["competition", "season"], sort=False):
        completed = grp[grp["status"] == "completed"]
        upcoming = int((grp["status"] == "scheduled").sum())
        played = len(completed)
        w = int((completed["result"] == "W").sum())
        d = int((completed["result"] == "D").sum())
        l = int((completed["result"] == "L").sum())
        gf = int(completed["goals_for"].dropna().sum()) if played else 0
        ga = int(completed["goals_against"].dropna().sum()) if played else 0

        grp_scored = grp.assign(
            _r_rank=grp["round"].map(lambda r: _ROUND_RANK.get(str(r), 0)),
        ).sort_values(["_r_rank", "date"], ascending=[False, False])
        latest_round = str(grp_scored.iloc[0]["round"]) if not grp_scored.empty else ""
        country = str(grp.iloc[0]["country"])

        records.append(
            {
                "competition": comp,
                "country": country,
                "season": seas,
                "played": played,
                "w": w,
                "d": d,
                "l": l,
                "gf": gf,
                "ga": ga,
                "gd": gf - ga,
                "upcoming": upcoming,
                "latest_round": latest_round,
            }
        )

    out = pd.DataFrame(records, columns=out_cols)
    out["_comp_ord"] = out["competition"].map(lambda c: _COMP_RANK.get(str(c), 99))
    out = (
        out.sort_values(["season", "_comp_ord", "competition"], ascending=[False, True, True])
        .drop(columns=["_comp_ord"])
        .reset_index(drop=True)
    )
    return out


def competition_matches(
    cup_df: pd.DataFrame,
    competition: str,
    season: str | None = None,
) -> pd.DataFrame:
    """Return all matches for competition (optionally filtered by season), sorted by date desc."""
    if cup_df.empty:
        return cup_df.copy()
    mask = cup_df["competition"] == competition
    if season is not None:
        mask &= cup_df["season"] == season
    sub = cup_df.loc[mask].copy()
    return sub.sort_values(["date", "home", "away"], ascending=[False, True, True]).reset_index(drop=True)
