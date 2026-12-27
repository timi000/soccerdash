"""Tests for player_stats.csv, soccer_story.players helpers, and Player Stats Streamlit views."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PROCESSED = ROOT / "data" / "processed"

sys.path.insert(0, str(ROOT / "src"))

from soccer_story import players as pl  # noqa: E402


@pytest.fixture(scope="module")
def players_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "player_stats.csv")


@pytest.fixture(scope="module")
def tables_df() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "league_tables.csv")


@pytest.fixture(scope="module")
def crests() -> dict:
    with (PROCESSED / "club_crests.json").open("r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 1. Data integrity: player_stats.csv
# ---------------------------------------------------------------------------
def test_player_stats_schema_and_integrity(
    players_df: pd.DataFrame, tables_df: pd.DataFrame, crests: dict
) -> None:
    required_cols = {
        "season", "league", "club", "player", "position",
        "games", "minutes", "goals", "assists", "goals_assists",
        "shots", "key_passes", "xg", "xa", "npg", "npxg",
        "yellow_cards", "red_cards", "source",
    }
    assert required_cols.issubset(set(players_df.columns))
    assert len(players_df) > 2000

    assert {"2026-27", "2025-26"}.issubset(set(players_df["season"].unique()))
    assert set(pl.LEAGUE_ORDER) == set(players_df["league"].unique())

    non_neg_cols = [
        "games", "minutes", "goals", "assists", "goals_assists",
        "shots", "key_passes", "npg", "yellow_cards", "red_cards",
    ]
    for col in non_neg_cols:
        vals = players_df[col].dropna() if col == "key_passes" else players_df[col]
        assert (vals >= 0).all(), f"Negative values found in {col}"

    assert (players_df["goals_assists"] == players_df["goals"] + players_df["assists"]).all()
    assert (players_df["npg"] <= players_df["goals"]).all()
    assert set(players_df["position"].unique()).issubset({"GK", "DF", "MF", "FW"})

    # 100% canonical club matching against league_tables.csv
    for lg, club in players_df[["league", "club"]].drop_duplicates().itertuples(index=False):
        canon = set(tables_df[tables_df["league"] == lg]["team"].unique())
        assert club in canon, f"Unmapped club {club!r} in {lg}"
        assert club in crests.get(lg, {}), f"Missing crest for {club!r} in {lg}"


# ---------------------------------------------------------------------------
# 2. Unit tests: soccer_story.players
# ---------------------------------------------------------------------------
def test_enrich_per_90_math_and_edge_cases() -> None:
    sample = pd.DataFrame([
        {
            "season": "2026-27", "league": "La Liga", "club": "Valencia", "player": "Player A",
            "position": "FW", "games": 10, "minutes": 900, "goals": 5, "assists": 3,
            "shots": 20, "key_passes": 10, "xg": 4.0, "xa": 2.5, "npg": 4,
        },
        {
            "season": "2026-27", "league": "La Liga", "club": "Valencia", "player": "Zero Min",
            "position": "MF", "games": 1, "minutes": 0, "goals": 0, "assists": 0,
            "shots": 0, "key_passes": 0, "xg": np.nan, "xa": np.nan, "npg": 0,
        },
    ])
    out = pl.enrich_per_90(sample)
    assert out.loc[0, "goals_assists"] == 8
    assert out.loc[0, "goals_p90"] == pytest.approx(0.5)
    assert out.loc[0, "assists_p90"] == pytest.approx(0.3)
    assert out.loc[0, "ga_p90"] == pytest.approx(0.8)
    assert out.loc[0, "xg_p90"] == pytest.approx(0.4)
    assert out.loc[0, "xa_p90"] == pytest.approx(0.25)
    assert out.loc[0, "shots_p90"] == pytest.approx(2.0)
    assert out.loc[0, "key_passes_p90"] == pytest.approx(1.0)
    assert out.loc[0, "g_minus_xg"] == pytest.approx(1.0)

    assert pd.isna(out.loc[1, "goals_p90"])
    assert pd.isna(out.loc[1, "ga_p90"])
    assert pd.isna(out.loc[1, "xg_p90"])
    assert pd.isna(out.loc[1, "g_minus_xg"])


def test_league_leaders_filters_and_laliga_tiebreak(players_df: pd.DataFrame) -> None:
    # Tie-break test: identical stats across leagues -> La Liga must rank #1
    tied = pd.DataFrame([
        {"season": "2026-27", "league": "Premier League", "club": "Arsenal", "player": "PL Striker", "position": "FW", "games": 10, "minutes": 900, "goals": 10, "assists": 2, "goals_assists": 12, "shots": 20, "key_passes": 5},
        {"season": "2026-27", "league": "La Liga", "club": "Valencia", "player": "LL Striker", "position": "FW", "games": 10, "minutes": 900, "goals": 10, "assists": 2, "goals_assists": 12, "shots": 20, "key_passes": 5},
        {"season": "2026-27", "league": "Serie A", "club": "Inter", "player": "SA Striker", "position": "FW", "games": 10, "minutes": 900, "goals": 10, "assists": 2, "goals_assists": 12, "shots": 20, "key_passes": 5},
    ])
    ranked = pl.league_leaders(tied, season="2026-27", min_minutes=270, sort_by="goals", top_n=10)
    assert ranked["league"].tolist() == ["La Liga", "Premier League", "Serie A"]
    assert ranked["rank"].tolist() == [1, 2, 3]

    # Real dataset check
    top_ll = pl.league_leaders(players_df, leagues="La Liga", season="2026-27", position="FW", min_minutes=270, sort_by="goals", top_n=15)
    assert len(top_ll) == 15
    assert (top_ll["league"] == "La Liga").all()
    assert (top_ll["position"] == "FW").all()
    assert (top_ll["minutes"] >= 270).all()
    assert top_ll["goals"].is_monotonic_decreasing


def test_club_squad_stats_valencia(players_df: pd.DataFrame) -> None:
    val = pl.club_squad_stats(players_df, league="La Liga", club="Valencia", season="2026-27")
    assert len(val) >= 15
    assert (val["club"] == "Valencia").all()
    assert (val["league"] == "La Liga").all()
    assert val["goals_assists"].is_monotonic_decreasing


def test_compare_players_output(players_df: pd.DataFrame) -> None:
    val = pl.club_squad_stats(players_df, league="La Liga", club="Valencia", season="2026-27")
    rm = pl.club_squad_stats(players_df, league="La Liga", club="Real Madrid", season="2026-27")
    cmp = pl.compare_players(players_df, val.iloc[0], rm.iloc[0], min_minutes=270)
    assert not cmp["table"].empty
    assert list(cmp["table"].columns) == ["Metric", "Player A", "Player B", "Delta"]
    assert not cmp["radar"].empty
    assert (cmp["radar"]["player_a_pct"].between(0, 100)).all()
    assert (cmp["radar"]["player_b_pct"].between(0, 100)).all()
    assert cmp["pool_size"] > 500


# ---------------------------------------------------------------------------
# 3. Streamlit AppTest smoke checks
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "script_name",
    [
        "section_players.py",
        "player_leaders.py",
        "player_comparison.py",
        "club_squad.py",
        "section_club.py",
    ],
)
def test_player_pages_smoke(script_name: str) -> None:
    at = AppTest.from_file(str(APP / script_name), default_timeout=30)
    at.run()
    assert not at.exception, f"{script_name} raised: {at.exception}"


def test_club_squad_defaults_to_valencia() -> None:
    at = AppTest.from_file(str(APP / "club_squad.py"), default_timeout=30)
    at.run()
    assert not at.exception
    selectboxes = {sb.label: sb.value for sb in at.selectbox}
    assert selectboxes.get("League") == "La Liga"
    assert selectboxes.get("Club") == "Valencia"
