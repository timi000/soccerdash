"""Rank by on the La Liga finances page offers every Club over time metric, once."""
import base64
import json
from pathlib import Path

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "laliga_finances.py"
BASIS_REVENUE = "Revenue"
BASIS_GROSS = "Gross revenue incl. player sales"

EXISTING_RATIOS = [
    "Net profit margin", "Debt ratio", "EBITDA / Debt", "EBITDA / Interest", "Wages / Revenue",
    "TV revenue / Revenue", "Matchday revenue / Revenue", "Competitions (incl. UEFA) / Revenue",
    "Commercial revenue / Revenue", "EBITDA / Revenue",
]
# Club over time label -> column
TIME_COLS = {
    "Revenue (€k)": "revenue",
    "Gross revenue incl. player sales (€k)": "gross_revenue",
    "Wages / staff costs (€k)": "wages",
    "Wages / Revenue": "wages_to_revenue",
    "Wages / Gross revenue incl. player sales": "wages_to_gross",
    "Player-trading result (€k)": "player_trading_result",
    "Matchday revenue (€k)": "matchday_rev",
    "Matchday share": "matchday_share",
    "Competitions (incl. UEFA) revenue (€k)": "competitions_rev",
    "Competitions (incl. UEFA) share": "competitions_share",
    "TV revenue (€k)": "tv_rev",
    "TV share": "tv_share",
    "Commercial revenue (€k)": "commercial_rev",
    "Commercial share": "commercial_share",
    "EBITDA (€k)": "ebitda",
    "Operating profit (€k)": "operating_profit",
    "Net profit (€k)": "net_profit",
    "Net profit margin": "net_profit_margin",
    "Total assets (€k)": "total_assets",
    "Total liabilities (€k)": "total_liabilities",
    "Debt ratio (liabilities / assets)": "debt_ratio",
    "Financial debt (€k)": "financial_debt",
    "Revenue / Financial debt": "revenue_to_financial_debt",
    "Financial debt, or total liabilities where not disclosed (€k)": "debt_or_liabilities",
    "Cash & equivalents (€k)": "cash",
    "Net debt (financial debt − cash) (€k)": "net_debt",
    "Borrowings incl. transfer debts (€k)": "borrowings",
    "EBITDA / Debt": "ebitda_to_debt",
    "Finance costs (€k)": "finance_costs",
    "EBITDA / Interest": "ebitda_to_interest",
    "Depreciation & amortisation (€k)": "d_and_a",
}
# Club over time ratio -> the existing Rank by label for the same column
SAME_AS = {
    "Wages / Revenue": "Wages / Revenue",
    "Matchday share": "Matchday revenue / Revenue",
    "Competitions (incl. UEFA) share": "Competitions (incl. UEFA) / Revenue",
    "TV share": "TV revenue / Revenue",
    "Commercial share": "Commercial revenue / Revenue",
    "Net profit margin": "Net profit margin",
    "Debt ratio (liabilities / assets)": "Debt ratio",
    "EBITDA / Debt": "EBITDA / Debt",
    "EBITDA / Interest": "EBITDA / Interest",
}
LOWER_BETTER = {"Debt ratio", "Wages / Revenue", "Wages / Gross revenue incl. player sales"}
GROSS_MAP = {"wages_to_revenue": "wages_to_gross", "net_profit_margin": "net_profit_margin_gross",
             "ebitda_margin": "ebitda_margin_gross", "tv_share": "tv_share_gross",
             "matchday_share": "matchday_share_gross", "competitions_share": "competitions_share_gross",
             "commercial_share": "commercial_share_gross"}


def _fin():
    return pd.read_csv(next(ROOT.glob("data/**/laliga_finances.csv")))


def _run(basis=BASIS_REVENUE):
    at = AppTest.from_file(str(APP), default_timeout=90).run()
    if basis != BASIS_REVENUE:
        at.radio(key="revenue_basis").set_value(basis).run()
    assert not at.exception, at.exception
    return at


def _arr(a):
    if isinstance(a, dict):
        return np.frombuffer(base64.b64decode(a["bdata"]), dtype=a["dtype"]).tolist()
    return list(a)


def _rank_fig(at):
    return json.loads(at.get("plotly_chart")[0].proto.spec)


def _rank_bars(at):
    """Clubs, values and labels of the ranking chart, top bar first (one trace per extraction source)."""
    spec = _rank_fig(at)
    rows = []
    for tr in spec["data"]:
        rows += list(zip(_arr(tr["y"]), [float(v) for v in _arr(tr["x"])], _arr(tr["text"])))
    order = spec["layout"]["yaxis"]["categoryarray"][::-1]  # stored bottom-to-top
    rows.sort(key=lambda t: order.index(t[0]))
    return [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], spec


def _expected_options(basis):
    opts = list(EXISTING_RATIOS)
    for lab in TIME_COLS:
        if lab in SAME_AS:
            continue
        if lab == "Wages / Gross revenue incl. player sales" and basis == BASIS_GROSS:
            continue  # on the gross basis, "Wages / Revenue" already ranks by wages_to_gross
        opts.append(lab)
    return opts


def test_rank_by_lists_every_club_over_time_metric_once():
    for basis in (BASIS_REVENUE, BASIS_GROSS):
        at = _run(basis)
        rank = at.selectbox(key="rank_by").options
        time = at.selectbox(key="time_metric").options
        assert {t.replace(" (gross basis)", "") for t in time} <= set(TIME_COLS)
        assert rank[:len(EXISTING_RATIOS)] == EXISTING_RATIOS
        assert rank == _expected_options(basis), (basis, rank)
        assert len(rank) == len(set(rank))
        # every Club over time metric is reachable in Rank by
        for lab in time:
            base = lab.replace(" (gross basis)", "")
            target = SAME_AS.get(base, base)
            if base == "Wages / Gross revenue incl. player sales" and basis == BASIS_GROSS:
                target = "Wages / Revenue"
            assert target in rank, (basis, lab)


def test_euro_metrics_formatted_as_thousands_and_largest_first():
    fin = _fin()
    at = _run()
    season = at.selectbox[0].value
    for lab, col in TIME_COLS.items():
        if not lab.endswith("(€k)") or lab not in at.selectbox(key="rank_by").options:
            continue
        at.selectbox(key="rank_by").select(lab).run()
        assert not at.exception, (lab, at.exception)
        clubs, vals, text, spec = _rank_bars(at)
        d = fin[(fin.season == season) & (fin.division == "Primera")]
        exp = d.dropna(subset=[col]).sort_values(col, ascending=False)
        assert clubs == exp.club.tolist(), lab
        assert np.allclose(vals, exp[col].tolist()), lab
        assert text == [f"{v:,.0f} €k" for v in exp[col]], (lab, text)
        assert vals == sorted(vals, reverse=True), lab
        missing = sorted(set(d.club) - set(exp.club))
        caps = [c.value for c in at.caption if c.value.startswith("Not shown")]
        if missing:
            assert caps and all(m in caps[0] for m in missing), (lab, caps)
            assert not set(missing) & set(clubs), lab


def test_ratio_sort_behaviour_unchanged():
    fin = _fin()
    at = _run()
    season = at.selectbox[0].value
    cols = {"Net profit margin": "net_profit_margin", "Debt ratio": "debt_ratio",
            "Wages / Revenue": "wages_to_revenue", "EBITDA / Debt": "ebitda_to_debt"}
    for lab, col in cols.items():
        at.selectbox(key="rank_by").select(lab).run()
        clubs, vals, text, spec = _rank_bars(at)
        assert vals == sorted(vals, reverse=lab not in LOWER_BETTER), lab
        assert all(t.endswith("%") or t.endswith("x") for t in text)
        assert len(vals) == fin[(fin.season == season) & (fin.division == "Primera")][col].notna().sum()


def test_revenue_basis_toggle_applies_to_rank_by():
    fin = _fin()
    at = _run(BASIS_GROSS)
    season = at.selectbox[0].value
    assert "Wages / Gross revenue incl. player sales" not in at.selectbox(key="rank_by").options
    at.selectbox(key="rank_by").select("Wages / Revenue").run()
    assert not at.exception, at.exception
    clubs, vals, text, spec = _rank_bars(at)
    assert "gross revenue incl. player sales" in spec["layout"]["title"]["text"]
    exp = fin[(fin.season == season) & (fin.division == "Primera")].dropna(subset=["wages_to_gross"]) \
        .sort_values("wages_to_gross")
    assert clubs == exp.club.tolist()
    assert np.allclose(vals, exp.wages_to_gross.tolist())
    at.selectbox(key="rank_by").select("TV revenue / Revenue").run()
    exp = fin[(fin.season == season) & (fin.division == "Primera")].dropna(subset=["tv_share_gross"]) \
        .sort_values("tv_share_gross", ascending=False)
    assert _rank_bars(at)[0] == exp.club.tolist()


def test_wages_gross_option_on_revenue_basis_and_basis_switch():
    fin = _fin()
    at = _run()
    season = at.selectbox[0].value
    at.selectbox(key="rank_by").select("Wages / Gross revenue incl. player sales").run()
    assert not at.exception, at.exception
    clubs, vals, text, spec = _rank_bars(at)
    exp = fin[(fin.season == season) & (fin.division == "Primera")].dropna(subset=["wages_to_gross"]) \
        .sort_values("wages_to_gross")
    assert clubs == exp.club.tolist()
    assert vals == sorted(vals)
    # switching to the gross basis removes the duplicate option without an error
    at.radio(key="revenue_basis").set_value(BASIS_GROSS).run()
    assert not at.exception, at.exception
    assert "Wages / Gross revenue incl. player sales" not in at.selectbox(key="rank_by").options


def test_season_and_division_filters_still_apply():
    fin = _fin()
    at = _run()
    at.selectbox(key="rank_by").select("Revenue (€k)").run()
    at.selectbox[0].set_value("2023-24").run()
    at.multiselect[0].set_value(["Primera", "Segunda"]).run()
    assert not at.exception, at.exception
    exp = fin[(fin.season == "2023-24") & fin.division.isin(["Primera", "Segunda"])].dropna(subset=["revenue"]) \
        .sort_values("revenue", ascending=False)
    clubs, vals, text, spec = _rank_bars(at)
    assert spec["layout"]["title"]["text"] == "Revenue (€k), 2023-24"
    assert clubs == exp.club.tolist()
