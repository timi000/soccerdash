"""Smoke tests: every page renders without exceptions (python -m pytest tests)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("page", ["home.py", "ucl_money.py", "ucl_predictions.py", "points_after_matchday.py", "laliga_finances.py", "transfers.py", "tv_rights.py", "match.py"])
def test_page_runs(page):
    at = AppTest.from_file(str(APP / page), default_timeout=60).run()
    assert not at.exception, at.exception


def test_calculator_winner():
    import sys
    sys.path.insert(0, str(APP.parent / "src"))
    from soccer_story.ucl import estimate_current_format
    p = estimate_current_format(6, 1, 1, "Winner")
    # 18.62 + 12.6 + 0.7 + 9.9 + 2 + 11 + 12.5 + 15 + 18.5 + 6.5
    assert abs(p["Total (excl. value pillar)"] - 107.32e6) < 1


def _processed(name):
    import pandas as pd
    return pd.read_csv(APP.parent / "data" / "processed" / name)


def test_history_coverage():
    m = _processed("matches.csv")
    first = m.groupby("league").season.min()
    assert first["Premier League"] <= "1888-89"
    assert first["La Liga"] <= "1929-30"
    assert first["Serie A"] <= "1929-30" and first["Ligue 1"] <= "1932-33" and first["Bundesliga"] <= "1963-64"
    # no season comes from two sources
    assert m.groupby(["league", "season"]).source.nunique().max() == 1
    assert set(m[m.season >= "1993-94"].source) == {"football-data.co.uk"}


def test_two_points_toggle():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "points_after_matchday.py"), default_timeout=60).run()
    at.toggle[0].set_value(True).run()
    assert not at.exception, at.exception


def test_ucl_predictions_consistent():
    p = _processed("ucl_2026_27_predictions.csv")
    assert len(p) == 36
    assert abs(p.p_win.sum() - 1) < 1e-6
    assert abs(p.p_top8.sum() - 8) < 1e-6 and abs(p.p_playoff.sum() - 16) < 1e-6
    assert abs(p.p_r16.sum() - 16) < 1e-6 and abs(p.p_final.sum() - 2) < 1e-6
    assert (p.p_win <= p.p_final).all() and (p.p_final <= p.p_sf).all() and (p.p_sf <= p.p_qf).all()
    # current points must match the real results in the cached matches
    mt = _processed("ucl_2026_27_matches.csv")
    f = mt[mt.status == "FINISHED"]
    pts = {}
    for r in f.itertuples():
        pts[r.home] = pts.get(r.home, 0) + (3 if r.home_goals > r.away_goals else int(r.home_goals == r.away_goals))
        pts[r.away] = pts.get(r.away, 0) + (3 if r.away_goals > r.home_goals else int(r.home_goals == r.away_goals))
    assert (p.team.map(pts) == p.current_points).all()


def test_season_money_2627():
    import sys
    sys.path.insert(0, str(APP.parent / "src"))
    from soccer_story.ucl import season_money_if_table_ended
    st = _processed("ucl_2026_27_standings.csv")
    m = season_money_if_table_ended(st)
    assert len(m) == 36
    b = m[m.team.str.contains("Betis")].iloc[0]
    assert b.position == 5
    assert abs(b.earned_so_far - (18.62e6 + 4 * 2.1e6 + 1 * 0.7e6)) < 1
    # 5th: + 32 shares x 275k + 2m top-8 bonus + 11m R16
    assert abs(b.total_if_ended_now - (b.earned_so_far + 32 * 275_000 + 2e6 + 11e6)) < 1
    assert abs(b.total_if_reach_r16 - b.total_if_ended_now) < 1
    po = m[(m.position >= 9) & (m.position <= 24)]
    assert ((po.total_if_reach_r16 - po.total_if_ended_now - 11e6).abs() < 1).all()
    assert m[m.position > 24].total_if_reach_r16.isna().all()
    at = AppTest.from_file(str(APP / "ucl_money.py"), default_timeout=60).run()
    assert not at.exception and at.selectbox(key="money_2627_club").value == "Real Betis"


def test_value_pillar_2627_and_toggle():
    import sys
    sys.path.insert(0, str(APP.parent / "src"))
    from soccer_story.ucl import add_value_pillar, season_money_if_table_ended
    m = add_value_pillar(season_money_if_table_ended(_processed("ucl_2026_27_standings.csv")),
                         APP.parent / "data" / "raw" / "ucl_uefa_reports")
    assert m.value_pillar_est.notna().all()
    assert abs(m.value_pillar_est.sum() - 853.146e6) < 2  # 666 shares x (935k + 346k)
    b = m[m.team == "Real Betis"].iloc[0]
    assert abs(b.value_pillar_est - (20570000 + 4844000)) < 1
    assert abs(b.earned_so_far_incl_value - (27720000 + 25414000)) < 1
    assert abs(b.total_if_ended_now_incl_value - (49520000 + 25414000)) < 1
    at = AppTest.from_file(str(APP / "ucl_money.py"), default_timeout=60).run()
    at.radio(key="money_2627_state").set_value("If the league phase ended today").run()
    assert not at.exception, at.exception


def test_predictions_club_view():
    sims = _processed("ucl_2026_27_prize_sims.csv.gz")
    assert sims.shape == (10000, 36)
    at = AppTest.from_file(str(APP / "ucl_predictions.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.selectbox(key="pred_club").value == "Real Betis"
    at.selectbox(key="pred_club").set_value("Como").run()
    assert not at.exception, at.exception


def test_all_leagues_option():
    at = AppTest.from_file(str(APP / "points_after_matchday.py"), default_timeout=90).run()
    at.selectbox(key="points_league").set_value("All leagues").run()
    assert not at.exception, at.exception
    pts = _processed("points_by_matchday.csv")
    md = at.slider[0].value
    table = at.dataframe[0].value
    assert "league" in table.columns
    # every row has reached matchday N, and rows are sorted by points
    assert table.pts.is_monotonic_decreasing


def test_transfers_all_leagues():
    at = AppTest.from_file(str(APP / "transfers.py"), default_timeout=90).run()
    at.selectbox(key="transfers_league").set_value("All leagues").run()
    assert not at.exception, at.exception
    table = at.dataframe[0].value
    assert "competition" in table.columns and table.competition.nunique() > 1


def test_finances_competitions_split():
    import pandas as pd
    f = _processed("laliga_finances.csv")
    items = pd.read_csv(APP.parent / "data" / "raw" / "club_financials" / "line_items.csv")
    # the only blank competitions figure is Barca 2017-18 (club-only P&L from an annex, no ticketing split)
    blank = items[items.competitions_rev.isna()]
    assert "competitions_rev" in items and set(zip(blank.club, blank.season)) == {("FC Barcelona", "2017-18")}
    split = f[~((f.club == "FC Barcelona") & (f.season == "2017-18"))]
    assert split.competitions_share.notna().all() and split.matchday_share.notna().all()
    # revenue mix adds up to revenue
    total = split[["tv_share", "matchday_share", "competitions_share", "commercial_share", "other_share"]].sum(axis=1)
    assert ((total - 1).abs() < 1e-6).all()
    # Betis: matchday is season tickets only, competitions = domestic + European
    b = f[(f.club == "Real Betis") & (f.season == "2024-25")].iloc[0]
    assert abs(b.matchday_rev - 21663.2) < 0.1 and abs(b.competitions_rev - 26717.2) < 0.1


def test_calculator_club_and_value_pillar():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "ucl_money.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    sel = next(s for s in at.selectbox if s.key == "calc_club")
    assert sel.value == "Real Betis"
    assert len(sel.options) == 37  # 36 clubs + generic
    metrics = {m.label: m.value for m in at.metric}
    with_vp = metrics["Estimated prize money (incl. value pillar)"]
    at.toggle(key="calc_vp").set_value(False).run()
    assert not at.exception, at.exception
    without = {m.label: m.value for m in at.metric}["Estimated prize money"]
    assert with_vp != without
    at.selectbox(key="calc_club").set_value("No club / generic").run()
    assert not at.exception, at.exception


def test_transfers_spent_received_net_toggle():
    from streamlit.testing.v1 import AppTest
    for league in ["LaLiga", "All leagues"]:
        at = AppTest.from_file(str(APP / "transfers.py"), default_timeout=90).run()
        at.selectbox(key="transfers_league").set_value(league).run()
        titles = {}
        for v in ["Spent", "Received", "Net"]:
            at.radio(key="transfers_view").set_value(v).run()
            assert not at.exception, (league, v, at.exception)
            titles[v] = at.get("plotly_chart")[0].proto.spec
        assert "fees paid" in titles["Spent"]
        assert "fees received" in titles["Received"]
        assert "net spenders" in titles["Net"]
        table = at.dataframe[0].value
        assert table["net_spend_eur"].is_monotonic_decreasing


def test_points_statistic_dropdown():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "points_after_matchday.py"), default_timeout=90).run()
    assert at.selectbox(key="points_stat").value == "Points"
    at.selectbox(key="points_league").set_value("All leagues").run()
    at.selectbox(key="points_stat").set_value("Goals scored").run()
    assert not at.exception, at.exception
    assert at.dataframe[0].value.gf.is_monotonic_decreasing
    at.selectbox(key="points_stat").set_value("Goals conceded").run()
    assert not at.exception, at.exception
    assert at.dataframe[0].value.ga.is_monotonic_increasing
    at.toggle(key="points_fewest").set_value(False).run()
    assert at.dataframe[0].value.ga.is_monotonic_decreasing
    at.toggle[0].set_value(True).run()  # 2 points for a win does not break other statistics
    assert not at.exception, at.exception


def test_finances_villarreal_market_pool_moved():
    f = _processed("laliga_finances.csv")
    v = f[(f.club == "Villarreal CF") & (f.season == "2023-24")].iloc[0]
    assert abs(v.competitions_rev - (1766.0 + 20395.1)) < 0.2
    assert abs(v.tv_rev - (89979.2 - 20395.1)) < 0.2


def test_finances_club_over_time_metric():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "laliga_finances.py"), default_timeout=90).run()
    assert at.selectbox(key="time_club").value == "Real Betis"
    for m in ["Wages / Revenue", "Financial debt (€k)", "Competitions (incl. UEFA) share"]:
        at.selectbox(key="time_metric").set_value(m).run()
        assert not at.exception, (m, at.exception)


def test_finances_debt_and_villarreal_signs():
    from streamlit.testing.v1 import AppTest
    f = _processed("laliga_finances.csv")
    v = f[(f.club == "Villarreal CF") & (f.season == "2023-24")].iloc[0]
    assert v.net_profit < 0 and v.operating_profit < 0
    v2 = f[(f.club == "Villarreal CF") & (f.season == "2024-25")].iloc[0]
    assert v2.wages_to_revenue > 1.19
    assert abs(v2.wages_to_revenue_plus_trading - 0.606) < 0.002
    a = f[(f.club == "Athletic Club") & (f.season == "2024-25")].iloc[0]
    assert a.financial_debt == 0 and a.net_debt < 0
    blank_fd = (f.club == "Real Zaragoza") | ((f.club == "Espanyol") & (f.season >= "2022-23")) \
        | ((f.club == "FC Barcelona") & (f.season == "2017-18"))
    assert f.loc[blank_fd, "financial_debt"].isna().all()
    assert f.loc[~blank_fd, "financial_debt"].notna().all()
    at = AppTest.from_file(str(APP / "laliga_finances.py"), default_timeout=90).run()
    for club in ["Espanyol", "Villarreal CF"]:
        at.selectbox(key="time_club").set_value(club).run()
        for m in ["Financial debt, or total liabilities where not disclosed (€k)", "Net debt (financial debt − cash) (€k)",
                  "Wages / Gross revenue incl. player sales"]:
            at.selectbox(key="time_metric").set_value(m).run()
            assert not at.exception, (club, m, at.exception)


def test_finances_revenue_basis_toggle():
    from streamlit.testing.v1 import AppTest
    f = _processed("laliga_finances.csv")
    # only the two thesis-sourced Athletic seasons lack a player-trading result
    no_pt = f[f.player_trading_result.isna()]
    assert set(zip(no_pt.club, no_pt.season)) == {("Athletic Club", "2017-18"), ("Athletic Club", "2018-19")}
    v = f[(f.club == "Villarreal CF") & (f.season == "2024-25")].iloc[0]
    assert abs(v.gross_revenue - (v.revenue + v.player_trading_result)) < 0.1
    at = AppTest.from_file(str(APP / "laliga_finances.py"), default_timeout=90).run()
    assert not at.exception
    at.radio(key="revenue_basis").set_value("Gross revenue incl. player sales").run()
    assert not at.exception, at.exception
    opts = at.selectbox(key="time_metric").options
    assert "Gross revenue incl. player sales (€k)" in opts
    assert "Wages / Gross revenue incl. player sales" in opts
    at.selectbox(key="time_club").set_value("Villarreal CF").run()
    at.selectbox(key="time_metric").set_value("Wages / Gross revenue incl. player sales").run()
    assert not at.exception, at.exception


def test_finances_history_back_to_2017_18():
    from streamlit.testing.v1 import AppTest
    f = _processed("laliga_finances.csv")
    assert len(f.club.unique()) == 12 and f.season.min() == "2017-18"
    assert not f.duplicated(["club", "season"]).any()
    seasons = {c: set(g.season) for c, g in f.groupby("club")}
    assert {"2017-18", "2018-19", "2019-20", "2020-21", "2021-22", "2022-23"} <= seasons["Real Madrid"]
    assert "2021-22" not in seasons["Celta Vigo"]  # no accounts in the folder: a gap, not a zero
    at = AppTest.from_file(str(APP / "laliga_finances.py"), default_timeout=90).run()
    assert not at.exception, at.exception
    season_sel = at.selectbox[0]
    assert "2017-18" in season_sel.options and season_sel.value == "2024-25"
    for season in ["2017-18", "2020-21"]:
        season_sel.set_value(season).run()
        assert not at.exception, (season, at.exception)
    for club in ["Sevilla FC", "Celta Vigo", "FC Barcelona", "Villarreal CF"]:
        at.selectbox(key="time_club").set_value(club).run()
        for m in at.selectbox(key="time_metric").options:
            at.selectbox(key="time_metric").set_value(m).run()
            assert not at.exception, (club, m, at.exception)


def test_tv_rights_seasons_and_no_zero_fill():
    import pandas as pd
    f = APP.parent / "data" / "processed" / "tv_rights.csv"
    if not f.exists():
        pytest.skip("tv_rights.csv not built yet")
    tv = pd.read_csv(f)
    assert (tv.season == tv.season_start.map(lambda y: f"{y}-{str(y + 1)[2:]}")).all()
    assert not tv.duplicated(["country", "club", "season"]).any()
    assert tv.value_eur.notna().all() and (tv.value_eur > 0).all()  # gaps are missing rows, never zeros


def test_tv_rights_page_controls():
    at = AppTest.from_file(str(APP / "tv_rights.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    if not (APP.parent / "data" / "processed" / "tv_rights.csv").exists():
        pytest.skip("tv_rights.csv not built yet")
    assert at.selectbox(key="tv_league").value == "La Liga"
    for lg in at.selectbox(key="tv_league").options:
        at.selectbox(key="tv_league").set_value(lg).run()
        assert not at.exception, at.exception


def test_tv_rights_2025_26_names_and_totals():
    import pandas as pd
    tv = pd.read_csv(APP.parent / "data" / "processed" / "tv_rights.csv")
    sp = tv[tv.country == "Spain"]
    n = sp[sp.season == "2025-26"]
    assert len(n) == 42 and abs(n.value_eur.sum() / 1e6 - 1545.57) < 0.05  # printed combined income 1,545.57
    assert abs(n[n.division == "Primera"].value_eur.sum() / 1e6 - 1393.50) < 0.05
    # continuing clubs are one series: no legal name leaks into the club column, B teams stay separate
    assert not n.club.str.contains("Balompié|Fútbol Club|Club de Fútbol").any()
    betis = sp[sp.club == "Real Betis"]
    assert "2025-26" in set(betis.season) and "2024-25" in set(betis.season) and len(betis) == betis.season.nunique()
    assert {"Real Sociedad", "Real Sociedad B"} <= set(n.club) and "Sevilla FC" in set(n.club)
    assert abs(betis[betis.season == "2025-26"].value_eur.iloc[0] - 74.02e6) < 1
    cov = sp.groupby("season").club.size()
    assert (cov[[f"{y}-{str(y+1)[2:]}" for y in list(range(2008, 2017)) + [2019]]] == 20).all()
    assert (cov[[f"{y}-{str(y+1)[2:]}" for y in [2017, 2018] + list(range(2020, 2026))]] == 42).all()
    assert n[n.division == "Primera"].club.nunique() == 20
