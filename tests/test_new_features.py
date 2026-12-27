"""Unit and Streamlit smoke tests for the Soccerdash features & refinements."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(ROOT / "src"))

from soccer_story import club as club_mod  # noqa: E402
from soccer_story import entertainment as ent  # noqa: E402
from soccer_story import matchday_tables as mdt  # noqa: E402
from soccer_story import most_improved as mi  # noqa: E402
from soccer_story import season_calculator as sc  # noqa: E402
from soccer_story import transfer_impact as ti  # noqa: E402

MATCHES = pd.read_csv(ROOT / "data" / "processed" / "matches.csv")
TABLES = pd.read_csv(ROOT / "data" / "processed" / "league_tables.csv")
PBM = pd.read_csv(ROOT / "data" / "processed" / "points_by_matchday.csv")
TRANSFERS = pd.read_csv(ROOT / "data" / "processed" / "transfer_totals.csv")
FINANCES = pd.read_csv(ROOT / "data" / "processed" / "laliga_finances.csv")
TV = pd.read_csv(ROOT / "data" / "processed" / "tv_rights.csv")
UCL_ST = pd.read_csv(ROOT / "data" / "processed" / "ucl_2026_27_standings.csv")
UCL_PM = pd.read_csv(ROOT / "data" / "processed" / "ucl_prize_money.csv")
with (ROOT / "data" / "processed" / "club_crests.json").open("r", encoding="utf-8") as _f:
    CRESTS = json.load(_f)


def test_season_calculator_unplayed_and_simulation():
    latest = sc.latest_season_for_league(MATCHES, "Premier League")
    assert latest == "2026-27"
    sub = MATCHES[(MATCHES.league == "Premier League") & (MATCHES.season == latest)]
    unplayed = sc.unplayed_fixtures(MATCHES, "Premier League", latest)
    assert len(sub) + len(unplayed) == 380
    preds = unplayed.assign(home_goals=pd.NA, away_goals=pd.NA)
    preds.iloc[:3, preds.columns.get_loc("home_goals")] = 2
    preds.iloc[:3, preds.columns.get_loc("away_goals")] = 0
    proj = sc.simulate_season_table(sub, preds, "Premier League", project_remaining_by_ppg=False)
    assert len(proj) == 20
    assert int(proj["played"].sum()) == 2 * (len(sub) + 3)
    assert int(proj["pts_gained"].sum()) == 9


def test_matchday_tables_home_plus_away_equals_overall():
    overall, home, away = mdt.tables_at_matchday(MATCHES, "La Liga", "2024-25", 20)
    assert len(overall) == 20
    assert (overall["played"] == 20).all()
    merged = (
        overall.set_index("team")[["played", "pts", "gf", "ga"]]
        .join(home.set_index("team")[["played", "pts", "gf", "ga"]], rsuffix="_h")
        .join(away.set_index("team")[["played", "pts", "gf", "ga"]], rsuffix="_a")
    )
    assert (merged["played"] == merged["played_h"] + merged["played_a"]).all()
    assert (merged["pts"] == merged["pts_h"] + merged["pts_a"]).all()
    assert (merged["gf"] == merged["gf_h"] + merged["gf_a"]).all()
    assert (merged["ga"] == merged["ga_h"] + merged["ga_a"]).all()


def test_form_table_last_8_games():
    form8 = mdt.form_table_at_matchday(MATCHES, "La Liga", "2024-25", 20, window=8)
    assert len(form8) == 20
    assert (form8["played"] == 8).all()
    assert (form8["pts"] == 3 * form8["w"] + form8["d"]).all()
    assert (form8["w"] + form8["d"] + form8["l"] == form8["played"]).all()
    assert (form8["gd"] == form8["gf"] - form8["ga"]).all()
    assert form8["form"].map(lambda s: len(s.split())).eq(8).all()

    # Early matchday (MD 4) should only have 4 games
    form4 = mdt.form_table_at_matchday(MATCHES, "La Liga", "2024-25", 4, window=8)
    assert (form4["played"] == 4).all()
    assert form4["form"].map(lambda s: len(s.split())).eq(4).all()


def test_historical_league_titles_exact_counts():
    # Real Madrid won 36 La Liga titles (with 2-pts/win through 1994-95 + H2H tiebreaker)
    rm = club_mod.league_titles(TABLES, "La Liga", "Real Madrid", completed_only=True, matches=MATCHES)
    assert len(rm) == 36
    assert "2006-07" in rm  # won on H2H over Barcelona
    assert "1934-35" not in rm  # Real Betis won under 2-pts/win
    assert "1980-81" not in rm  # Real Sociedad won on H2H

    barca = club_mod.league_titles(TABLES, "La Liga", "Barcelona", completed_only=True, matches=MATCHES)
    assert len(barca) == 29  # 28 through 2024-25 + 2025-26

    atleti = club_mod.league_titles(TABLES, "La Liga", "Atlético Madrid", completed_only=True, matches=MATCHES)
    assert len(atleti) == 11

    # Check other top leagues
    liv = club_mod.league_titles(TABLES, "Premier League", "Liverpool", completed_only=True, matches=MATCHES)
    utd = club_mod.league_titles(TABLES, "Premier League", "Man United", completed_only=True, matches=MATCHES)
    assert len(liv) == 20 and len(utd) == 20

    bayern = club_mod.league_titles(TABLES, "Bundesliga", "Bayern Munich", completed_only=True, matches=MATCHES)
    assert len(bayern) == 34

    psg = club_mod.league_titles(TABLES, "Ligue 1", "Paris SG", completed_only=True, matches=MATCHES)
    assert len(psg) == 14


def test_club_rivals_gap_sign_negative_for_deficit():
    # Pick a club that is NOT in 1st place in La Liga 2026-27 (e.g. #3)
    sub = TABLES[(TABLES["league"] == "La Liga") & (TABLES["season"] == "2026-27")].sort_values("position")
    mid_club = sub.iloc[4]["team"]
    mid_pts = int(sub.iloc[4]["pts"])
    rivals = club_mod.current_table_rivals(TABLES, "La Liga", "2026-27", mid_club, window=2)
    assert not rivals.empty
    for r in rivals.itertuples(index=False):
        assert r.pts_diff == mid_pts - r.pts
        if r.pts > mid_pts:
            assert r.pts_diff < 0, "Rival with more points must show a negative gap (deficit)"
        elif r.pts < mid_pts:
            assert r.pts_diff > 0, "Rival with fewer points must show a positive gap (lead)"
        else:
            assert r.pts_diff == 0


def test_club_crests_cover_all_current_clubs():
    for lg in ["La Liga", "Premier League", "Serie A", "Bundesliga", "Ligue 1"]:
        sub = MATCHES[(MATCHES["league"] == lg) & (MATCHES["season"] == "2026-27")]
        teams = sorted(set(sub["home"]) | set(sub["away"]))
        for t in teams:
            url = club_mod.club_crest_url(CRESTS, lg, t)
            assert url is not None and url.startswith("https://"), f"Missing crest for {lg}: {t}"


def test_club_profile_real_madrid():
    slices = club_mod.recent_slices(MATCHES, "La Liga", "Real Madrid")
    assert len(slices["last_10"]) == 10
    assert len(slices["last_6_home"]) == 6 and (slices["last_6_home"]["venue"] == "H").all()
    assert len(slices["last_6_away"]) == 6 and (slices["last_6_away"]["venue"] == "A").all()
    ll_teams = sorted(set(MATCHES[MATCHES.league == "La Liga"]["home"]))
    ucl = club_mod.club_ucl_status(UCL_ST, UCL_PM, "Real Madrid", ll_teams)
    assert ucl["in_current_ucl"] is True
    fin, tv = club_mod.club_revenue_history(FINANCES, TV, "La Liga", "Real Madrid", ll_teams)
    assert not fin.empty and not tv.empty
    tr = club_mod.club_transfer_history(TRANSFERS, "La Liga", "Real Madrid", ll_teams)
    assert not tr.empty


def test_most_improved_same_md_and_full_season():
    assert mi.previous_season("2026-27") == "2025-26"
    assert mi.previous_season("2000-01") == "1999-00"

    comp_md, new_md = mi.same_matchday_yoy(MATCHES, "La Liga", "2026-27", 15)
    assert len(comp_md) + len(new_md) == 20
    assert (comp_md["delta_pts"] == comp_md["pts"] - comp_md["pts_prev"]).all()
    assert (comp_md["delta_pos"] == comp_md["pos_prev"] - comp_md["position"]).all()
    assert comp_md["delta_pts"].is_monotonic_decreasing

    comp_full, new_full = mi.full_season_yoy(TABLES, "La Liga", "2025-26")
    assert len(comp_full) + len(new_full) == 20
    assert (comp_full["delta_pts"] == comp_full["pts"] - comp_full["pts_prev"]).all()

    hist = mi.biggest_historical_turnarounds(TABLES, "La Liga", top_n=10)
    assert len(hist) == 10
    assert (hist["delta_pts"] > 0).all()


def test_entertainment_index_12_factors_and_defaults():
    assert ent.DEFAULT_DIRECTIONS["goals_per_game"] is True
    assert ent.DEFAULT_DIRECTIONS["avg_position_change"] is True
    assert ent.DEFAULT_DIRECTIONS["mid_table_strength"] is True
    assert ent.DEFAULT_DIRECTIONS["bottom_strength"] is True
    assert ent.DEFAULT_DIRECTIONS["big_win_rate"] is False
    assert ent.DEFAULT_DIRECTIONS["blowout_rate"] is False
    for gap_key in (
        "title_race_gap", "top5_gap", "ucl_race_gap",
        "euro_drama_gap", "relegation_race_gap", "relegation_tightness_gap",
    ):
        assert ent.DEFAULT_DIRECTIONS[gap_key] is False

    sub_m = MATCHES[MATCHES.season.isin(["2023-24", "2024-25"]) & MATCHES.league.isin(["La Liga", "Bundesliga"])]
    sub_lt = TABLES[TABLES.season.isin(["2023-24", "2024-25"]) & TABLES.league.isin(["La Liga", "Bundesliga"])]
    sub_pbm = PBM[PBM.season.isin(["2023-24", "2024-25"]) & PBM.league.isin(["La Liga", "Bundesliga"])]

    raw = ent.compute_raw_factors(sub_m, sub_lt, sub_pbm, last_n_matchdays=12, completed_only=True)
    assert len(raw) == 4
    assert (raw["window_matchdays"] == 12).all()
    for f in ent.FACTORS:
        assert raw[f.key].notna().all(), f"NaN in {f.key}"

    scored = ent.score_entertainment(raw)
    assert len(scored) == 4
    assert scored["entertainment_index"].between(0, 100).all()
    assert list(scored["rank"]) == [1, 2, 3, 4]


def test_transfer_impact_join_and_metrics():
    joined, stats = ti.join_transfers_and_tables(TRANSFERS, TABLES, completed_only=True)
    # Ankaraspor 2009-10 has a transfer row but no results: the club withdrew that season.
    assert stats["total_transfer_rows"] - stats["matched_rows"] <= 1
    _, top5 = ti.join_transfers_and_tables(TRANSFERS, TABLES[TABLES["league"].isin(
        ["La Liga", "Premier League", "Serie A", "Bundesliga", "Ligue 1"])], completed_only=True)
    assert top5["matched_rows"] == top5["total_transfer_rows"]
    assert len(joined) > 3000
    reg_1y = ti.regression_summary(joined, "spend_m", "pts")
    reg_3y = ti.regression_summary(joined, "rolling_3y_spend_m", "pts")
    assert reg_1y["pearson_r"] > 0.3
    assert reg_3y["pearson_r"] > reg_1y["pearson_r"]
    buckets = ti.title_rate_by_spend_bucket(joined, "spend_rank")
    assert len(buckets) == 4
    assert buckets.iloc[0]["win_rate_pct"] > buckets.iloc[-1]["win_rate_pct"]


def test_mgladbach_preserved_unmerged():
    bl_teams = set(MATCHES[MATCHES.league == "Bundesliga"]["home"])
    assert "M'Gladbach" in bl_teams and "M'gladbach" in bl_teams
    ll_teams = set(MATCHES[MATCHES.league == "La Liga"]["home"])
    assert "Villarreal" in ll_teams and "Villareal" not in ll_teams


@pytest.mark.parametrize("page", [
    "streamlit_app.py",
    "home.py",
    "club.py",
    "match.py",
    "table_by_matchday.py",
    "season_table_calculator.py",
    "league_table_calculator.py",
    "points_after_matchday.py",
    "most_improved.py",
    "entertainment_index.py",
    "transfer_impact.py",
    "goals_per_game.py",
])
def test_pages_render(page):
    at = AppTest.from_file(str(APP / page), default_timeout=60).run()
    assert not at.exception, at.exception


@pytest.mark.parametrize("page", [
    "home.py", "section_club.py", "section_league_table.py", "section_ucl.py",
    "section_transfers.py", "section_finances.py", "section_analytics.py",
])
def test_top_level_section_pages(page):
    at = AppTest.from_file(str(APP / page), default_timeout=120).run()
    assert not at.exception, at.exception
    if page != "home.py":
        assert len(at.tabs) >= 2


def test_navigation_has_exactly_8_pages():
    src = (APP / "streamlit_app.py").read_text()
    assert src.count("st.Page(") == 8


def _m(rows):
    return pd.DataFrame(rows, columns=["home", "away", "home_goals", "away_goals"])


def test_tiebreak_h2h_for_laliga_and_seriea_including_projected():
    # A and B level on 4 pts; B has better GD but A beat B in the (projected) H2H game
    played = _m([("A", "C", 1, 0), ("B", "C", 5, 0), ("B", "D", 0, 0), ("C", "D", 0, 0)])
    preds = _m([("A", "B", 1, 0)]).assign(home_goals=lambda d: d.home_goals.astype(object))
    for lg in ("La Liga", "Serie A"):
        proj = sc.simulate_season_table(played, preds, lg)
        top = proj.set_index("team")
        assert top.at["A", "position"] < top.at["B", "position"]
    # Real tie: A and B both 4 pts, A won H2H, B better GD
    played2 = _m([("A", "B", 1, 0), ("B", "C", 6, 0), ("A", "C", 0, 1), ("B", "D", 0, 0), ("A", "D", 0, 0)])
    for lg in ("La Liga", "Serie A"):
        t2 = sc.build_table(played2, league=lg).set_index("team")
        assert t2.at["A", "pts"] == t2.at["B", "pts"] == 4
        assert t2.at["A", "position"] < t2.at["B", "position"]
    for lg in ("Premier League", "Bundesliga", "Ligue 1"):
        t2 = sc.build_table(played2, league=lg).set_index("team")
        assert t2.at["B", "position"] < t2.at["A", "position"]  # GD beats H2H


def test_tiebreak_three_way_h2h_minitable():
    # A, B, C all on 3 pts from a cycle; mini-table level on pts, decided by H2H GD
    m = _m([("A", "B", 3, 0), ("B", "C", 1, 0), ("C", "A", 1, 0), ("D", "A", 0, 0), ("D", "B", 0, 0), ("D", "C", 0, 0)])
    t3 = sc.build_table(m, league="La Liga")
    trio = t3[t3.team.isin(["A", "B", "C"])].sort_values("position").team.tolist()
    assert trio[0] == "A"  # H2H GD +2 vs B -2, C 0
    assert trio == ["A", "C", "B"]


def test_assign_matchdays_valid_schedule():
    for lg in ("La Liga", "Premier League", "Bundesliga"):
        season = sc.latest_season_for_league(MATCHES, lg)
        sub = MATCHES[(MATCHES.league == lg) & (MATCHES.season == season)]
        unp = sc.unplayed_fixtures(MATCHES, lg, season)
        sched = sc.assign_matchdays(unp, sub)
        assert len(sched) == len(unp) and (sched.matchday > 0).all()
        for _, g in sched.groupby("matchday"):
            clubs = pd.concat([g.home, g.away])
            assert clubs.is_unique
        first = int(pd.concat([sub.home, sub.away]).value_counts().max()) + 1
        assert sched.matchday.min() == first
        preds = sched.assign(home_goals=pd.NA, away_goals=pd.NA)
        first_md = preds.matchday == first
        preds.loc[first_md, "home_goals"] = 1
        preds.loc[first_md, "away_goals"] = 1
        proj = sc.simulate_season_table(sub, preds, lg)
        assert int(proj.pts_gained.sum()) == 2 * int(first_md.sum())


def test_predictor_matchday_selector_apptest():
    at = AppTest.from_file(str(APP / "season_table_calculator.py"), default_timeout=60).run()
    assert not at.exception
    sel = [s for s in at.selectbox if s.label == "Matchday"][0]
    opts = sel.options
    assert opts[-1] == "All remaining matchdays" and opts[0].startswith("Matchday")
    assert sel.index == 0  # defaults to the next matchday
    sel.set_value(sel.options[1]).run()
    assert not at.exception
    [s for s in at.selectbox if s.label == "Matchday"][0].set_value("All remaining matchdays").run()
    assert not at.exception


def test_season_axes_forced_to_category_and_gladbach_tv_match():
    sys.path.insert(0, str(APP))
    import plotly.express as px
    from utils import fix_season_axes
    from soccer_story.club_names import build_team_matcher

    seasons = [f"{y}-{str(y + 1)[2:]}" for y in range(2008, 2026)]
    fig = fix_season_axes(px.line(pd.DataFrame({"season": seasons, "v": range(len(seasons))}), x="season", y="v"))
    assert fig.layout.xaxis.type == "category"
    assert list(fig.layout.xaxis.categoryarray) == seasons  # 2012-13 .. 2025-26 not dropped
    bl = sorted(set(MATCHES[MATCHES.league == "Bundesliga"]["home"]))
    assert build_team_matcher(bl)("Bor. Monchengladbach") in ("M'gladbach", "M'Gladbach")


def test_official_fixtures_2026_27_complete_and_canonical():
    fx_path = ROOT / "data" / "processed" / "fixtures_2026_27.csv"
    assert fx_path.exists()
    fx = pd.read_csv(fx_path)
    expected = {
        "La Liga": 380,
        "Premier League": 380,
        "Serie A": 380,
        "Bundesliga": 306,
        "Ligue 1": 306,
    }
    m26 = MATCHES[MATCHES["season"] == "2026-27"]
    for lg, exp_n in expected.items():
        g = fx[fx["league"] == lg]
        assert len(g) == exp_n, f"{lg}: expected {exp_n}, got {len(g)}"
        canon = set(m26[m26["league"] == lg]["home"]) | set(m26[m26["league"] == lg]["away"])
        assert set(g["home_team"]) == canon
        assert set(g["away_team"]) == canon
        assert len(set(zip(g["home_team"], g["away_team"]))) == exp_n


# Freeze the 2026-27 snapshot so these checks survive later data refreshes.
MATCHES_SNAPSHOT = MATCHES[MATCHES["date"] <= "2026-12-14"]


def test_remaining_fixtures_uses_official_matchdays_and_excludes_played_md23():
    fx = pd.read_csv(ROOT / "data" / "processed" / "fixtures_2026_27.csv")
    rem, is_official, src = sc.remaining_fixtures(MATCHES_SNAPSHOT, "La Liga", "2026-27", official_fixtures=fx)
    assert is_official is True
    assert src == "fixturedownload.com"
    assert int(rem["matchday"].min()) == 17
    assert len(rem[rem["matchday"] == 17]) == 10
    # Brought-forward MD 23 games (Barca-Atleti & Real Sociedad-Real Madrid) were played on Dec 2
    md23 = rem[rem["matchday"] == 23]
    assert len(md23) == 8
    md23_pairs = set(zip(md23["home"], md23["away"]))
    assert ("Barcelona", "Atlético Madrid") not in md23_pairs
    assert ("Real Sociedad", "Real Madrid") not in md23_pairs


def test_official_matchdays_2026_27_tables_and_yoy():
    MATCHES = MATCHES_SNAPSHOT
    fx = pd.read_csv(ROOT / "data" / "processed" / "fixtures_2026_27.csv")
    assert mdt.max_matchday_for_season(MATCHES, "La Liga", "2026-27", fx) == 16
    expected = {"Premier League": 15, "Serie A": 15, "Bundesliga": 13, "Ligue 1": 14}
    for lg, md in expected.items():
        assert mdt.max_matchday(MATCHES, lg, "2026-27", fx) == md

    overall, home, away = mdt.tables_at_matchday(MATCHES, "La Liga", "2026-27", 16, fx)
    assert len(overall) == 20 and (overall["played"] == 16).all()
    games = mdt.season_team_games(MATCHES, "La Liga", "2026-27", fx)
    upto16 = games[games["matchday"] <= 16]
    pairs = set(zip(upto16["team"], upto16["opponent"]))
    for h, a in [("Barcelona", "Atlético Madrid"), ("Real Sociedad", "Real Madrid")]:
        g = games[(games["team"] == h) & (games["opponent"] == a) & games["is_home"]]
        assert (g["matchday"] == 23).all() and len(g) == 1
        assert not upto16[(upto16["team"] == h) & (upto16["opponent"] == a) & upto16["is_home"]].shape[0]
    # at MD 23 those clubs gain the brought-forward game
    o23, _, _ = mdt.tables_at_matchday(MATCHES, "La Liga", "2026-27", 23, fx)
    assert int(o23.set_index("team").at["Barcelona", "played"]) == 17

    comp, new = mi.same_matchday_yoy(MATCHES, "La Liga", "2026-27", 16, official_fixtures=fx)
    assert (comp["played"] == 16).all()

    form = mdt.form_table_at_matchday(MATCHES, "La Liga", "2026-27", 16, official_fixtures=fx)
    assert (form["played"] == 8).all()
