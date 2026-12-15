"""TV rights page: rundown of TV rights per club per season, with club and season filters."""
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app"
TV = APP.parent / "data" / "processed" / "tv_rights.csv"

pytestmark = pytest.mark.skipif(not TV.exists(), reason="tv_rights.csv not built yet")


def _run():
    at = AppTest.from_file(str(APP / "tv_rights.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    return at


def _rundown(at, league):
    """The rundown table is the dataframe whose first column is 'Club' (league totals start with 'Season')."""
    for d in at.dataframe:
        df = d.value
        if list(df.columns)[:1] == ["Club"] and "TV money (€m)" in df.columns:
            return df
    # the 2025-26 La Liga distribution table also starts with 'Club (series name)'; never matched above
    raise AssertionError(f"no rundown table for {league}")


def _data():
    return pd.read_csv(TV)


def test_default_is_full_rundown_for_every_league():
    tv = _data()
    at = _run()
    for lg in at.selectbox(key="tv_league").options:
        at.selectbox(key="tv_league").set_value(lg).run()
        assert not at.exception, at.exception
        src = tv[tv.league == lg]
        clubs = at.multiselect(key=f"tv_rundown_clubs_{lg}")
        seasons = at.multiselect(key=f"tv_rundown_seasons_{lg}")
        assert sorted(clubs.value) == sorted(src.club.unique())
        assert sorted(seasons.value) == sorted(src.season.unique())
        rd = _rundown(at, lg)
        assert len(rd) == len(src)
        assert "Rundown: TV rights per club per season" in [h.value for h in at.subheader]


def test_values_in_eur_millions_match_source_and_no_zero_fill():
    tv = _data()
    at = _run()
    rd = _rundown(at, "La Liga")
    src = tv[tv.league == "La Liga"]
    merged = rd.merge(src, left_on=["Club", "Season"], right_on=["club", "season"], how="left")
    assert merged.value_eur.notna().all()
    assert ((merged["TV money (€m)"] - merged.value_eur / 1e6).abs() < 1e-9).all()
    assert (rd["TV money (€m)"] > 0).all()
    assert "Source" in rd.columns and rd.Source.notna().all()
    # division only exists for La Liga 2025-26; other rows stay blank, never invented
    assert "Division" in rd.columns
    assert (rd.Division.fillna("") != "").sum() == src.division.notna().sum()


def test_division_hidden_when_league_has_none():
    at = _run()
    at.selectbox(key="tv_league").set_value("Premier League").run()
    rd = _rundown(at, "Premier League")
    assert list(rd.columns) == ["Club", "Season", "TV money (€m)", "Source"]


def test_club_and_season_filters():
    tv = _data()
    at = _run()
    at.multiselect(key="tv_rundown_clubs_La Liga").set_value(["Real Betis", "Sevilla"]).run()
    at.multiselect(key="tv_rundown_seasons_La Liga").set_value(["2023-24", "2024-25"]).run()
    assert not at.exception, at.exception
    rd = _rundown(at, "La Liga")
    exp = tv[(tv.league == "La Liga") & tv.club.isin(["Real Betis", "Sevilla"]) & tv.season.isin(["2023-24", "2024-25"])]
    assert len(rd) == len(exp)
    assert set(rd.Club) <= {"Real Betis", "Sevilla"}
    assert set(rd.Season) <= {"2023-24", "2024-25"}


def test_empty_filter_means_all():
    tv = _data()
    at = _run()
    at.multiselect(key="tv_rundown_clubs_La Liga").set_value([]).run()
    at.multiselect(key="tv_rundown_seasons_La Liga").set_value([]).run()
    assert not at.exception, at.exception
    assert len(_rundown(at, "La Liga")) == (tv.league == "La Liga").sum()


def test_existing_sections_kept():
    at = _run()
    subs = [h.value for h in at.subheader]
    assert "League total by season" in subs and "Club over time" in subs
    assert any(s.endswith("distribution by club") for s in subs)
    at.selectbox(key="tv_league").set_value("Eredivisie").run()
    assert any("placeholder" in w.value for w in at.warning)


def _figures(at):
    import json
    figs = []
    for el in at.get("plotly_chart"):
        figs.append(json.loads(el.proto.spec))
    return figs


def test_distribution_by_club_bars_labelled_in_millions():
    tv = _data()
    at = _run()
    dist = [f for f in _figures(at) if any(t.get("orientation") == "h" for t in f["data"])]
    assert len(dist) == 1
    src = tv[(tv.league == "La Liga") & (tv.season == "2025-26")].set_index("club").value_eur / 1e6
    seen = 0
    for tr in dist[0]["data"]:
        assert tr.get("text"), "bar labels missing"
        for club, label in zip(tr["y"], tr["text"]):
            assert label == f"{src[club]:,.1f}"
            assert float(label.replace(",", "")) < 1000  # millions, not euros
            seen += 1
    assert seen == len(src)


def test_club_over_time_labels_still_in_millions():
    tv = _data()
    at = _run()
    src = tv[(tv.league == "La Liga") & (tv.club == "Real Betis")].set_index("season").value_eur / 1e6
    figs = [f for f in _figures(at) if f["layout"].get("title", {}).get("text", "").startswith("Real Betis:")]
    assert len(figs) == 1
    seen = 0
    for tr in figs[0]["data"]:
        assert tr.get("text"), "club over time bar labels missing"
        for s, label in zip(tr["x"], tr["text"]):
            assert label == f"{src[s]:,.1f}"
            seen += 1
    assert seen == len(src)


def _hchart(at):
    hs = [f for f in _figures(at) if any(t.get("orientation") == "h" for t in f["data"])]
    assert len(hs) == 1
    return hs[0]


def _has_detail_table(at):
    return any(list(d.value.columns)[:1] == ["Club (series name)"] for d in at.dataframe)


def test_club_chart_season_selector_defaults_to_latest_for_every_league():
    tv = _data()
    at = _run()
    for lg in at.selectbox(key="tv_league").options:
        at.selectbox(key="tv_league").set_value(lg).run()
        assert not at.exception, at.exception
        src = tv[tv.league == lg]
        latest = src.loc[src.season_start.idxmax(), "season"]
        sb = at.selectbox(key=f"tv_club_chart_season_{lg}")
        assert sb.value == latest
        assert sorted(sb.options) == sorted(src.season.unique())
        fig = _hchart(at)
        assert fig["layout"]["title"]["text"] == f"{lg} {latest}: TV money by club (€m)"
        exp = src[src.season == latest].set_index("club").value_eur / 1e6
        seen = {}
        for tr in fig["data"]:
            assert tr.get("text"), "bar labels missing"
            for club, label in zip(tr["y"], tr["text"]):
                seen[club] = label
        assert set(seen) == set(exp.index)
        for club, label in seen.items():
            assert label == f"{exp[club]:,.1f}"


def test_club_chart_other_season_and_no_invented_division():
    tv = _data()
    at = _run()
    at.selectbox(key="tv_club_chart_season_La Liga").set_value("2012-13").run()
    assert not at.exception, at.exception
    fig = _hchart(at)
    assert len(fig["data"]) == 1  # one colour: no division recorded
    exp = tv[(tv.league == "La Liga") & (tv.season == "2012-13")].set_index("club").value_eur / 1e6
    tr = fig["data"][0]
    assert len(tr["y"]) == len(exp)
    for club, label in zip(tr["y"], tr["text"]):
        assert label == f"{exp[club]:,.1f}"
    assert "2012-13 distribution by club" in [h.value for h in at.subheader]
    assert not _has_detail_table(at)
    # rundown filters still present
    assert at.multiselect(key="tv_rundown_clubs_La Liga") is not None


def test_laliga_2025_26_detail_table_kept_and_division_colours():
    at = _run()
    assert _has_detail_table(at)
    assert len(_hchart(at)["data"]) == 2  # Primera and Segunda
    assert any("printed combined income" in c.value for c in at.caption)


def test_club_chart_other_league_season_switch():
    tv = _data()
    at = _run()
    at.selectbox(key="tv_league").set_value("Premier League").run()
    at.selectbox(key="tv_club_chart_season_Premier League").set_value("2015-16").run()
    assert not at.exception, at.exception
    fig = _hchart(at)
    assert len(fig["data"]) == 1
    exp = tv[(tv.league == "Premier League") & (tv.season == "2015-16")].set_index("club").value_eur / 1e6
    tr = fig["data"][0]
    assert set(tr["y"]) == set(exp.index)
    for club, label in zip(tr["y"], tr["text"]):
        assert label == f"{exp[club]:,.1f}"
    assert not _has_detail_table(at)
