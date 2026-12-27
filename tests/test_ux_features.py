"""Focused tests for URL-synced state, inline crests/links, Club Comparison, Overview hub, and GitHub Action."""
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
from soccer_story import overview as ov  # noqa: E402


def _load_crests() -> dict:
    with (PROCESSED / "club_crests.json").open("r", encoding="utf-8") as f:
        return json.load(f)


def test_club_profile_url():
    url = utils.club_profile_url("La Liga", "Valencia")
    assert url == "club?league=La+Liga&club=Valencia"
    url2 = utils.club_profile_url("Premier League", "Man City")
    assert url2 == "club?league=Premier+League&club=Man+City"


def test_get_and_set_qp(monkeypatch):
    fake_qp = {}
    monkeypatch.setattr(utils.st, "query_params", fake_qp)

    assert utils.get_qp("league", "La Liga") == "La Liga"
    utils.set_qp(league="La Liga", club="Valencia", empty="", missing=None)
    assert fake_qp == {"league": "La Liga", "club": "Valencia"}
    assert utils.get_qp("league") == "La Liga"
    assert utils.get_qp("club") == "Valencia"

    # Clearing a param removes it
    utils.set_qp(club="")
    assert "club" not in fake_qp
    assert utils.get_qp("club", "Valencia") == "Valencia"


def test_add_crest_and_link_columns_single_and_multi_league():
    crests = _load_crests()

    df = pd.DataFrame({"#": [1, 2], "Club": ["Valencia", "Real Madrid"], "Pts": [30, 40]})
    aug, cfg = utils.add_crest_and_link_columns(df, "Club", "La Liga", crests)
    assert list(aug.columns) == ["#", "Crest", "Club", "Pts", "Profile"]
    assert aug["Crest"].iloc[0].startswith("https://")
    assert aug["Profile"].iloc[0] == "club?league=La+Liga&club=Valencia"
    assert "Crest" in cfg and "Profile" in cfg

    # Transfermarkt competition names & uncovered-league handling
    tr_df = pd.DataFrame({
        "club": ["FC Barcelona", "AFC Ajax"],
        "competition": ["LaLiga", "Championship"],
        "expenditure_eur": [100_000_000, 50_000_000],
    })
    tr_aug, _ = utils.add_crest_and_link_columns(tr_df, "club", "competition", crests)
    assert tr_aug["Crest"].iloc[0].startswith("https://")
    assert tr_aug["Profile"].iloc[0] == "club?league=La+Liga&club=Barcelona"
    assert pd.isna(tr_aug["Crest"].iloc[1]) or tr_aug["Crest"].iloc[1] is None
    assert pd.isna(tr_aug["Profile"].iloc[1]) or tr_aug["Profile"].iloc[1] is None


def test_overview_hub_helpers():
    matches = pd.read_csv(PROCESSED / "matches.csv")
    tables = pd.read_csv(PROCESSED / "league_tables.csv")
    pts = pd.read_csv(PROCESSED / "points_by_matchday.csv")
    fx = pd.read_csv(PROCESSED / "fixtures_2026_27.csv")

    upcoming = ov.upcoming_matchday_fixtures(fx, matches, season="2026-27")
    assert list(upcoming.keys())[0] == "La Liga"
    assert fx["league"].nunique() == 8
    assert 0 < len(upcoming) <= 8
    for lg, lg_df in upcoming.items():
        assert not lg_df.empty
        assert {"matchday", "date", "home_team", "away_team"} <= set(lg_df.columns)

    risers, fallers, md = ov.biggest_movers_snapshot(matches, fx, season="2026-27", top_n=5)
    assert md > 0
    assert len(risers) == 5 and len(fallers) == 5
    assert int(risers["delta_pts"].iloc[0]) >= int(fallers["delta_pts"].iloc[0])

    races = ov.tightest_races_snapshot(tables, matches, pts, season="2026-27")
    rdf = races["races_df"]
    assert len(rdf) == 9
    assert rdf["League"].iloc[0] == "La Liga"
    assert races["tightest_title"] is not None
    assert races["tightest_relegation"] is not None
    assert races["most_entertaining"] is not None


def test_github_action_workflow_yaml():
    wf_path = ROOT / ".github" / "workflows" / "update-data.yml"
    assert wf_path.exists()
    text = wf_path.read_text(encoding="utf-8")
    assert "\t" not in text, "YAML files must not contain tabs"
    try:
        import yaml  # optional dependency
        data = yaml.safe_load(text)
        assert isinstance(data, dict)
        triggers = data.get("on") or data.get(True)
        assert triggers is not None
        assert "0 8 * * 1,4" in [s["cron"] for s in triggers["schedule"]]
        assert "workflow_dispatch" in triggers
    except ImportError:
        pass
    assert 'cron: "0 8 * * 1,4"' in text
    assert "workflow_dispatch:" in text
    assert "scripts/build_data.py --only matchday" in text
    assert "pytest -q" in text
    assert "git diff --quiet data/processed" in text


def test_club_profile_defaults_and_query_params():
    at = AppTest.from_file(str(APP / "club.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="club_league").value == "La Liga"
    assert at.selectbox(key="club_name").value == "Valencia"

    at_qp = AppTest.from_file(str(APP / "club.py"), default_timeout=60)
    at_qp.query_params["league"] = "Premier League"
    at_qp.query_params["club"] = "Arsenal"
    at_qp.run()
    assert not at_qp.exception, at_qp.exception
    assert at_qp.selectbox(key="club_league").value == "Premier League"
    assert at_qp.selectbox(key="club_name").value == "Arsenal"


def test_club_comparison_and_section_club():
    at_cmp = AppTest.from_file(str(APP / "club_comparison.py"), default_timeout=60).run()
    assert not at_cmp.exception, at_cmp.exception
    assert at_cmp.selectbox(key="cmp_league_a").value == "La Liga"
    assert at_cmp.selectbox(key="cmp_club_a").value == "Valencia"
    assert at_cmp.selectbox(key="cmp_league_b").value == "La Liga"
    assert at_cmp.selectbox(key="cmp_club_b").value == "Real Madrid"

    # Cross-league comparison
    at_cmp.selectbox(key="cmp_league_b").set_value("Premier League").run()
    assert not at_cmp.exception, at_cmp.exception

    # Section tabs render all 3 subpages without conflict
    at_sec = AppTest.from_file(str(APP / "section_club.py"), default_timeout=60).run()
    assert not at_sec.exception, at_sec.exception


@pytest.mark.parametrize("page", ["home.py", "table_by_matchday.py", "most_improved.py", "transfers.py", "entertainment_index.py"])
def test_upgraded_pages_render_cleanly(page):
    at = AppTest.from_file(str(APP / page), default_timeout=60).run()
    assert not at.exception, at.exception

def test_cup_matches_and_section_ucl():
    at = AppTest.from_file(str(APP / "cup_matches.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="cup_comp").value == "UEFA Champions League"

    at.selectbox(key="cup_comp").set_value("Copa del Rey").run()
    assert not at.exception, at.exception

    at_sec = AppTest.from_file(str(APP / "section_ucl.py"), default_timeout=120).run()
    assert not at_sec.exception, at_sec.exception


def test_financial_efficiency_and_section_finances():
    at = AppTest.from_file(str(APP / "financial_efficiency.py"), default_timeout=60).run()
    assert not at.exception, at.exception

    # Switch to Transfer Spend Efficiency view
    at.radio(key="eff_view").set_value("Transfer Spend Efficiency (Points per €M Spend)").run()
    assert not at.exception, at.exception

    at_sec = AppTest.from_file(str(APP / "section_finances.py"), default_timeout=120).run()
    assert not at_sec.exception, at_sec.exception
