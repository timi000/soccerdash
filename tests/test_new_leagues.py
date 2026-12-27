"""Coverage and page checks for Primeira Liga, Eredivisie, Süper Lig and Brasileirão Série A."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PROCESSED = ROOT / "data" / "processed"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(APP))

import utils  # noqa: E402
from soccer_story import club, club_names, matchday, most_improved, overview, season_calculator as sc  # noqa: E402

NEW = {"Primeira Liga": "1994-95", "Eredivisie": "1993-94", "Süper Lig": "1994-95", "Brasileirão Série A": "2012-13"}


@pytest.fixture(scope="module")
def matches() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "matches.csv")


@pytest.fixture(scope="module")
def tables() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "league_tables.csv")


@pytest.fixture(scope="module")
def fixtures() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "fixtures_2026_27.csv")


def test_league_order_puts_la_liga_first(matches):
    order = utils.sort_leagues(matches["league"].unique())
    assert order == club_names.LEAGUE_ORDER
    assert order[0] == "La Liga"
    assert utils.sort_leagues(["Zeta", "Eredivisie", "La Liga"]) == ["La Liga", "Eredivisie", "Zeta"]


@pytest.mark.parametrize("league,first", NEW.items())
def test_new_league_matches(matches, tables, league, first):
    m = matches[matches["league"] == league]
    assert not m.empty
    assert set(m["source"]) == {"football-data.co.uk"}
    assert m["season"].min() == first and m["season"].max() == "2026-27"
    assert m["season"].str.fullmatch(r"\d{4}-\d{2}").all()
    assert m["date"].notna().all()
    assert not m.duplicated(["season", "home", "away"]).any()
    t = tables[tables["league"] == league]
    assert t["played"].sum() == 2 * len(m)


def test_extra_league_loader(tmp_path):
    (tmp_path / "BRA.csv").write_text(
        "Country,League,Season,Date,Time,Home,Away,HG,AG,Res\n"
        "Brazil,Serie A,2026,01/02/2026,20:00,Flamengo RJ,Botafogo RJ,2,1,H\n"
        "Brazil,Serie A,2026,02/02/2026,20:00,Santos,Palmeiras,,,\n"
        "Brazil,Serie A,2027,01/02/2027,20:00,Santos,Palmeiras,0,0,D\n",
        encoding="utf-8",
    )
    (df,) = matchday.load_extra_leagues(tmp_path)
    assert len(df) == 1
    row = df.iloc[0]
    assert (row.HomeTeam, row.AwayTeam, row.season, row.league) == ("Flamengo", "Botafogo", "2026-27", "Brasileirão Série A")


def test_crests_cover_current_clubs(tables):
    crests = json.loads((PROCESSED / "club_crests.json").read_text(encoding="utf-8"))
    for league in NEW:
        cur = set(tables[(tables["league"] == league) & (tables["season"] == "2026-27")]["team"])
        assert cur <= set(crests[league])
        assert all(u.startswith("https://a.espncdn.com/") and u.endswith(".png") for u in crests[league].values())


def test_player_stats_for_new_leagues(tables):
    p = pd.read_csv(PROCESSED / "player_stats.csv")
    for league in NEW:
        for season in ("2025-26", "2026-27"):
            sub = p[(p["league"] == league) & (p["season"] == season)]
            teams = set(tables[(tables["league"] == league) & (tables["season"] == season)]["team"])
            assert set(sub["club"]) == teams
            assert sub["minutes"].sum() > 0 and sub["goals"].sum() > 0


def test_fixtures_and_missing_feed(matches, fixtures):
    for league in ("Primeira Liga", "Eredivisie", "Süper Lig"):
        fx = fixtures[fixtures["league"] == league]
        assert len(fx) == 306 and fx["home_team"].nunique() == 18
        m = matches[(matches["league"] == league) & (matches["season"] == "2026-27")]
        assert set(zip(m["home"], m["away"])) <= set(zip(fx["home_team"], fx["away_team"]))
        _, official, _ = sc.remaining_fixtures(matches, league, "2026-27", official_fixtures=fixtures)
        assert official

    bra = "Brasileirão Série A"
    assert bra not in set(fixtures["league"])
    partial = matches.drop(matches[(matches["league"] == bra) & (matches["season"] == "2026-27")].index[-20:])
    rem, official, src = sc.remaining_fixtures(partial, bra, "2026-27", official_fixtures=fixtures)
    assert not official and src == "generated" and len(rem) == 20
    assert bra not in overview.upcoming_matchday_fixtures(fixtures, matches)
    comp, _ = most_improved.same_matchday_yoy(matches, bra, "2026-27", 10, official_fixtures=fixtures)
    assert not comp.empty


def test_zones_tiebreaks_and_titles(matches, tables):
    assert sc.zone_label("Brasileirão Série A", 1, 20) == "Libertadores"
    assert sc.zone_label("Brasileirão Série A", 17, 20) == "Relegation"
    assert sc.zone_label("Eredivisie", 4, 18) == "UEL"
    assert sc.zone_label("Primeira Liga", 16, 16) == "Relegation"
    assert "Head-to-head" in sc.tiebreak_rule("Süper Lig")
    assert sc.tiebreak_rule("Brasileirão Série A").startswith("Wins")

    winners = club.historical_league_winners(matches, "Eredivisie").set_index("season")["champion"]
    assert "2019-20" not in winners.index
    assert winners["2009-10"] == "Twente"
    assert "2026-27" not in most_improved.completed_seasons(tables) or all(
        "2026-27" in most_improved.completed_seasons(tables, lg) for lg in club_names.LEAGUE_ORDER
    )


def test_transfer_names_match(tables):
    tr = pd.read_csv(PROCESSED / "transfer_totals.csv")
    for league, team in (("Primeira Liga", "Sporting CP"), ("Eredivisie", "Ajax"),
                         ("Süper Lig", "İstanbul Başakşehir"), ("Brasileirão Série A", "Flamengo")):
        teams = tables.loc[tables["league"] == league, "team"].unique().tolist()
        assert not club.club_transfer_history(tr, league, team, teams).empty


@pytest.mark.parametrize("page,key", [
    ("club.py", "club_league"),
    ("club_squad.py", "squad_league"),
    ("club_comparison.py", "cmp_league_b"),
    ("table_by_matchday.py", "tbm_league"),
    ("season_table_calculator.py", "stc_league"),
    ("most_improved.py", "mi_league"),
    ("player_leaders.py", "pl_league_sel"),
    ("player_comparison.py", "pc_lg_b"),
    ("points_after_matchday.py", "points_league"),
    ("league_table_calculator.py", "ltc_league"),
    ("match.py", "match_league"),
])
def test_pages_render_new_leagues(page, key):
    at = AppTest.from_file(str(APP / page), default_timeout=90).run()
    assert not at.exception, at.exception
    options = [o for o in at.selectbox(key=key).options if o in club_names.LEAGUE_ORDER]
    assert options == club_names.LEAGUE_ORDER
    for league in NEW:
        at.selectbox(key=key).set_value(league).run()
        assert not at.exception, (league, at.exception)


@pytest.mark.parametrize("page,key", [("entertainment_index.py", "ent_leagues"), ("goals_per_game.py", "gpg_leagues")])
def test_multiselect_pages_render_new_leagues(page, key):
    at = AppTest.from_file(str(APP / page), default_timeout=120).run()
    at.multiselect(key=key).set_value(["Brasileirão Série A"]).run()
    assert not at.exception, at.exception
    at.multiselect(key=key).set_value(list(NEW)).run()
    assert not at.exception, at.exception


def test_efficiency_page_new_leagues():
    at = AppTest.from_file(str(APP / "financial_efficiency.py"), default_timeout=90).run()
    assert not at.exception, at.exception
    at.radio(key="eff_view").set_value("Transfer Spend Efficiency (Points per €M Spend)").run()
    at.multiselect(key="eff_tr_leagues").set_value(list(NEW)).run()
    assert not at.exception, at.exception
