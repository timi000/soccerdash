"""Head-to-head helpers combining domestic league matches with UEFA club competitions.

Uses ``data/processed/matches.csv`` (domestic leagues) together with
``data/processed/european_matches.csv`` (UEFA Champions League / European Cup,
UEFA Europa League / UEFA Cup, UEFA Conference League), built by
``scripts/build_european_matches.py``, and optionally
``data/processed/domestic_cup_h2h.csv`` (domestic cups, built by
``scripts/build_domestic_cup_h2h.py``).
"""
from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

EUROPEAN_COMPETITIONS: list[str] = [
    "UEFA Champions League",
    "UEFA Europa League",
    "UEFA Conference League",
]

DOMESTIC_CUP_COMPETITIONS: list[str] = [
    "Copa del Rey",
    "FA Cup",
    "EFL Cup",
    "Coppa Italia",
    "DFB-Pokal",
    "Coupe de France",
    "Taça de Portugal",
    "KNVB Beker",
    "Turkish Cup",
    "Copa do Brasil",
]

H2H_COLUMNS: list[str] = [
    "date",
    "season",
    "competition",
    "round",
    "home",
    "away",
    "home_goals",
    "away_goals",
    "winner",
]

SUMMARY_COLUMNS: list[str] = [
    "competition",
    "meetings",
    "club_a_wins",
    "draws",
    "club_b_wins",
    "club_a_goals",
    "club_b_goals",
]


def _pair_mask(df: pd.DataFrame, club_a: str, club_b: str) -> pd.Series:
    return ((df["home"] == club_a) & (df["away"] == club_b)) | (
        (df["home"] == club_b) & (df["away"] == club_a)
    )


def _add_winner(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["winner"] = "Draw"
    df.loc[df["home_goals"] > df["away_goals"], "winner"] = df["home"]
    df.loc[df["home_goals"] < df["away_goals"], "winner"] = df["away"]
    return df


def combined_h2h_matches(
    league_matches_df: pd.DataFrame,
    european_matches_df: pd.DataFrame | None,
    club_a: str,
    club_b: str,
    competitions: Iterable[str] | None = None,
    cup_matches_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """All meetings between ``club_a`` and ``club_b`` across domestic leagues and UEFA competitions.

    Parameters
    ----------
    league_matches_df:
        Domestic league matches (``matches.csv`` schema: home, away, home_goals,
        away_goals, date, league, season, ...). The ``league`` value becomes ``competition``.
    european_matches_df:
        European competition matches (``european_matches.csv`` schema). May be None or empty.
    club_a, club_b:
        Canonical club names (as in ``matches.csv``).
    competitions:
        Optional iterable of competition names to keep, e.g.
        ``["La Liga", "UEFA Champions League"]``. ``None`` keeps everything.
    cup_matches_df:
        Optional domestic cup matches (``domestic_cup_h2h.csv`` schema, same columns
        as ``european_matches.csv``). ``None`` (default) keeps the previous behaviour.

    Returns
    -------
    DataFrame with columns ``date, season, competition, round, home, away,
    home_goals, away_goals, winner`` sorted by date descending (newest first).
    ``winner`` is a club name or ``"Draw"`` (a penalty shoot-out does not change
    the recorded score, so such matches count as draws on the scoreline).
    """
    frames: list[pd.DataFrame] = []

    if league_matches_df is not None and len(league_matches_df):
        lg = league_matches_df[_pair_mask(league_matches_df, club_a, club_b)].copy()
        if len(lg):
            lg["competition"] = lg["league"]
            lg["round"] = ""
            frames.append(lg)

    if european_matches_df is not None and len(european_matches_df):
        eu = european_matches_df[_pair_mask(european_matches_df, club_a, club_b)].copy()
        if len(eu):
            if "round" not in eu.columns:
                eu["round"] = ""
            frames.append(eu)

    if cup_matches_df is not None and len(cup_matches_df):
        cp = cup_matches_df[_pair_mask(cup_matches_df, club_a, club_b)].copy()
        if len(cp):
            if "round" not in cp.columns:
                cp["round"] = ""
            if "competition" not in cp.columns and "league" in cp.columns:
                cp["competition"] = cp["league"]
            frames.append(cp)

    if not frames:
        return pd.DataFrame(columns=H2H_COLUMNS)

    out = pd.concat(frames, ignore_index=True, sort=False)
    out = out[out["home_goals"].notna() & out["away_goals"].notna()].copy()
    out["home_goals"] = out["home_goals"].astype(int)
    out["away_goals"] = out["away_goals"].astype(int)
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["round"] = out["round"].fillna("").astype(str)
    out["season"] = out["season"].astype(str)
    out = _add_winner(out)

    if competitions is not None:
        keep = set(competitions)
        out = out[out["competition"].isin(keep)]

    # Guard against the same European match appearing twice.
    out = out.drop_duplicates(subset=["competition", "date", "home", "away"])
    out = out.sort_values(
        ["date", "competition", "home"], ascending=[False, True, True], kind="stable"
    )
    return out[H2H_COLUMNS].reset_index(drop=True)


def h2h_summary_by_competition(
    h2h_df: pd.DataFrame,
    club_a: str,
    club_b: str,
) -> pd.DataFrame:
    """Wins / draws / losses and goals for ``club_a`` vs ``club_b`` per competition, plus an overall row.

    Returns a DataFrame with columns ``competition, meetings, club_a_wins, draws,
    club_b_wins, club_a_goals, club_b_goals``. The last row is
    ``competition == "All competitions"``. Competitions follow their order of first
    appearance in ``h2h_df``.
    """
    rows: list[dict] = []

    def summarize(label: str, sub: pd.DataFrame) -> dict:
        a_home = sub["home"] == club_a
        a_goals = sub["home_goals"].where(a_home, sub["away_goals"])
        b_goals = sub["away_goals"].where(a_home, sub["home_goals"])
        return {
            "competition": label,
            "meetings": int(len(sub)),
            "club_a_wins": int((sub["winner"] == club_a).sum()),
            "draws": int((sub["winner"] == "Draw").sum()),
            "club_b_wins": int((sub["winner"] == club_b).sum()),
            "club_a_goals": int(a_goals.sum()) if len(sub) else 0,
            "club_b_goals": int(b_goals.sum()) if len(sub) else 0,
        }

    if h2h_df is not None and len(h2h_df):
        comps = list(dict.fromkeys(h2h_df["competition"].tolist()))
        if any(c in DOMESTIC_CUP_COMPETITIONS for c in comps):
            # Domestic league(s) first, then domestic cups, then UEFA competitions.
            def rank(c: str) -> int:
                if c in DOMESTIC_CUP_COMPETITIONS:
                    return 1
                if c in EUROPEAN_COMPETITIONS:
                    return 2
                return 0

            def sub_rank(c: str) -> int:
                if c in DOMESTIC_CUP_COMPETITIONS:
                    return DOMESTIC_CUP_COMPETITIONS.index(c)
                if c in EUROPEAN_COMPETITIONS:
                    return EUROPEAN_COMPETITIONS.index(c)
                return 0

            comps = sorted(comps, key=lambda c: (rank(c), sub_rank(c)))
        for comp in comps:
            rows.append(summarize(comp, h2h_df[h2h_df["competition"] == comp]))
        rows.append(summarize("All competitions", h2h_df))
    else:
        rows.append(summarize("All competitions", pd.DataFrame(columns=H2H_COLUMNS)))
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS)


def all_h2h_clubs(
    league_matches_df: pd.DataFrame,
    european_matches_df: pd.DataFrame | None,
    cup_matches_df: pd.DataFrame | None = None,
) -> list[str]:
    """Sorted list of clubs appearing in domestic league, European competition or (optionally) domestic cup matches."""
    clubs: set[str] = set()
    if league_matches_df is not None and len(league_matches_df):
        clubs |= set(league_matches_df["home"].dropna()) | set(league_matches_df["away"].dropna())
    if european_matches_df is not None and len(european_matches_df):
        clubs |= set(european_matches_df["home"].dropna()) | set(european_matches_df["away"].dropna())
    if cup_matches_df is not None and len(cup_matches_df):
        clubs |= set(cup_matches_df["home"].dropna()) | set(cup_matches_df["away"].dropna())
    return sorted(c for c in clubs if isinstance(c, str) and c.strip())
