"""Tests for UCL/domestic cup data & helpers and cross-league financial efficiency."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd
import pytest

from soccer_story.cups import (
    COMPETITION_ORDER,
    club_cup_matches,
    club_cup_summary,
    competition_matches,
)
from soccer_story.efficiency import (
    LEAGUE_ORDER,
    REVENUE_LEAGUES,
    revenue_efficiency,
    transfer_efficiency,
)

PROCESSED = ROOT / "data" / "processed"


@pytest.fixture(scope="module")
def cup_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "cup_matches.csv")


@pytest.fixture(scope="module")
def rev_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "club_revenues_europe.csv")


@pytest.fixture(scope="module")
def tables_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "league_tables.csv")


@pytest.fixture(scope="module")
def transfers_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "transfer_totals.csv")


@pytest.fixture(scope="module")
def laliga_fin_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "laliga_finances.csv")


# ---------------------------------------------------------------------------
# 1. cup_matches.csv data integrity
# ---------------------------------------------------------------------------
def test_cup_matches_schema_and_coverage(cup_df: pd.DataFrame, tables_df: pd.DataFrame) -> None:
    expected_cols = [
        "competition", "country", "season", "date", "round",
        "home", "away", "home_goals", "away_goals", "status", "source",
    ]
    assert list(cup_df.columns) == expected_cols
    assert len(cup_df) > 500

    assert set(COMPETITION_ORDER).issubset(set(cup_df["competition"].unique()))
    assert {"2025-26", "2026-27"}.issubset(set(cup_df["season"].unique()))
    assert set(cup_df["status"].unique()).issubset({"completed", "scheduled"})

    completed = cup_df[cup_df["status"] == "completed"]
    assert len(completed) > 400
    assert completed["home_goals"].notna().all()
    assert completed["away_goals"].notna().all()
    assert (completed["home_goals"] >= 0).all()
    assert (completed["away_goals"] >= 0).all()

    scheduled = cup_df[cup_df["status"] == "scheduled"]
    assert scheduled["home_goals"].isna().all()
    assert scheduled["away_goals"].isna().all()

    # All 96 top-5-league clubs in 2026-27 should appear in 2026-27 cup matches
    cup26_teams = set(cup_df[cup_df["season"] == "2026-27"]["home"]).union(
        cup_df[cup_df["season"] == "2026-27"]["away"]
    )
    lt26 = tables_df[(tables_df["season"] == "2026-27") & tables_df["league"].isin(REVENUE_LEAGUES)]
    lt26_teams = set(lt26["team"])
    assert lt26_teams.issubset(cup26_teams)

    # Regression check: Betis CF in Qualifying Round must not be mapped to Real Betis
    betis_qual = cup_df[
        (cup_df["round"] == "Qualifying Round")
        & ((cup_df["home"] == "Real Betis") | (cup_df["away"] == "Real Betis"))
    ]
    assert betis_qual.empty


# ---------------------------------------------------------------------------
# 2. cups.py helpers
# ---------------------------------------------------------------------------
def test_club_cup_matches_and_summary(cup_df: pd.DataFrame) -> None:
    rm = club_cup_matches(cup_df, "Real Madrid", season="2026-27")
    assert not rm.empty
    assert set(rm["venue"].unique()).issubset({"Home", "Away"})
    assert rm["date"].is_monotonic_decreasing
    assert {"UEFA Champions League", "Copa del Rey"}.issubset(set(rm["competition"].unique()))

    rm_ucl = club_cup_matches(cup_df, "Real Madrid", competition="UEFA Champions League", season="2026-27")
    assert (rm_ucl["competition"] == "UEFA Champions League").all()

    summary = club_cup_summary(cup_df, "Real Madrid", season="2026-27")
    assert list(summary["competition"]) == ["UEFA Champions League", "Copa del Rey"]
    for _, row in summary.iterrows():
        assert row["played"] == row["w"] + row["d"] + row["l"]
        assert row["gd"] == row["gf"] - row["ga"]
        assert isinstance(row["latest_round"], str) and len(row["latest_round"]) > 0

    # Unknown club returns empty DataFrame with expected columns
    empty_m = club_cup_matches(cup_df, "Nonexistent FC")
    assert empty_m.empty
    assert "result" in empty_m.columns
    empty_s = club_cup_summary(cup_df, "Nonexistent FC")
    assert empty_s.empty
    assert "latest_round" in empty_s.columns


def test_competition_matches(cup_df: pd.DataFrame) -> None:
    cdr = competition_matches(cup_df, "Copa del Rey", season="2026-27")
    assert not cdr.empty
    assert (cdr["competition"] == "Copa del Rey").all()
    assert (cdr["season"] == "2026-27").all()
    assert cdr["date"].is_monotonic_decreasing


# ---------------------------------------------------------------------------
# 3. club_revenues_europe.csv data integrity
# ---------------------------------------------------------------------------
def test_club_revenues_schema_and_verified_values(
    rev_df: pd.DataFrame, tables_df: pd.DataFrame
) -> None:
    expected_cols = ["season", "league", "club", "revenue_eur_m", "source", "notes"]
    assert list(rev_df.columns) == expected_cols
    assert len(rev_df) >= 200
    assert set(rev_df["league"].unique()) == set(REVENUE_LEAGUES)
    assert rev_df["revenue_eur_m"].notna().all()
    assert (rev_df["revenue_eur_m"] > 0).all()
    assert not rev_df.duplicated(subset=["season", "league", "club"]).any()

    # Every club must match a canonical team in league_tables.csv
    canonical_teams = set(tables_df["team"].unique())
    assert set(rev_df["club"].unique()).issubset(canonical_teams)

    # Verified Deloitte Football Money League 2026 (2024-25 season) top 5
    r25 = rev_df[rev_df["season"] == "2024-25"].set_index("club")["revenue_eur_m"]
    assert r25["Real Madrid"] == pytest.approx(1161.0)
    assert r25["Barcelona"] == pytest.approx(974.8)
    assert r25["Bayern Munich"] == pytest.approx(860.6)
    assert r25["Paris SG"] == pytest.approx(837.0)
    assert r25["Liverpool"] == pytest.approx(836.1)

    # Verified Deloitte Football Money League 2025 (2023-24 season) #1
    r24 = rev_df[rev_df["season"] == "2023-24"].set_index("club")["revenue_eur_m"]
    assert r24["Real Madrid"] == pytest.approx(1045.5)


# ---------------------------------------------------------------------------
# 4. efficiency.py helpers
# ---------------------------------------------------------------------------
def test_transfer_efficiency_real_and_zero_spend(
    tables_df: pd.DataFrame, transfers_df: pd.DataFrame
) -> None:
    te = transfer_efficiency(tables_df, transfers_df, seasons=["2024-25"])
    assert not te.empty
    # La Liga must appear first
    assert te.iloc[0]["league"] == "La Liga"
    assert set(te["league"].unique()) == set(LEAGUE_ORDER)
    # No infinities anywhere
    for col in ["pts_per_m_gross_spend", "pts_per_m_net_spend", "gross_spend_m_per_pt", "net_spend_m_per_pt"]:
        assert not np.isinf(te[col].dropna()).any()

    # Synthetic zero-spend and negative-net-spend edge cases -> NaN
    syn_tables = pd.DataFrame([
        {"league": "La Liga", "season": "2024-25", "position": 1, "team": "Club Zero", "played": 38, "w": 20, "d": 10, "l": 8, "gf": 60, "ga": 30, "gd": 30, "pts": 70},
        {"league": "La Liga", "season": "2024-25", "position": 2, "team": "Club Profit", "played": 38, "w": 18, "d": 10, "l": 10, "gf": 50, "ga": 35, "gd": 15, "pts": 64},
        {"league": "La Liga", "season": "2024-25", "position": 3, "team": "Club Spend", "played": 38, "w": 15, "d": 10, "l": 13, "gf": 45, "ga": 40, "gd": 5, "pts": 55},
    ])
    syn_transfers = pd.DataFrame([
        {"club": "Club Zero", "competition": "LaLiga", "season": 2024, "expenditure_eur": 0, "income_eur": 5_000_000},
        {"club": "Club Profit", "competition": "LaLiga", "season": 2024, "expenditure_eur": 10_000_000, "income_eur": 25_000_000},
        {"club": "Club Spend", "competition": "LaLiga", "season": 2024, "expenditure_eur": 50_000_000, "income_eur": 10_000_000},
    ])
    res = transfer_efficiency(syn_tables, syn_transfers).set_index("club")
    assert pd.isna(res.loc["Club Zero", "pts_per_m_gross_spend"])
    assert pd.isna(res.loc["Club Zero", "pts_per_m_net_spend"])
    assert res.loc["Club Profit", "pts_per_m_gross_spend"] == pytest.approx(6.4)
    assert pd.isna(res.loc["Club Profit", "pts_per_m_net_spend"])
    assert res.loc["Club Spend", "pts_per_m_gross_spend"] == pytest.approx(55 / 50)
    assert res.loc["Club Spend", "pts_per_m_net_spend"] == pytest.approx(55 / 40)


def test_revenue_efficiency_cross_league_and_laliga_supplement(
    tables_df: pd.DataFrame, rev_df: pd.DataFrame, laliga_fin_df: pd.DataFrame
) -> None:
    re_base = revenue_efficiency(tables_df, rev_df, seasons=["2024-25"])
    assert not re_base.empty
    assert re_base.iloc[0]["league"] == "La Liga"
    assert set(re_base["league"].unique()) == set(REVENUE_LEAGUES)

    re_plus = revenue_efficiency(tables_df, rev_df, laliga_fin_df=laliga_fin_df, seasons=["2024-25"])
    # Supplementing with laliga_finances should add more La Liga clubs without duplicating Deloitte clubs
    ll_base = re_base[re_base["league"] == "La Liga"]
    ll_plus = re_plus[re_plus["league"] == "La Liga"]
    assert len(ll_plus) > len(ll_base)
    assert not re_plus.duplicated(subset=["season", "league", "club"]).any()

    # Real Madrid should keep Deloitte source (priority 0)
    rm = ll_plus[ll_plus["club"] == "Real Madrid"].iloc[0]
    assert "Deloitte" in rm["source"]
    assert rm["pts_per_100m_rev"] == pytest.approx(rm["pts"] / (rm["revenue_eur_m"] / 100.0))
    assert rm["rev_m_per_pt"] == pytest.approx(rm["revenue_eur_m"] / rm["pts"])
