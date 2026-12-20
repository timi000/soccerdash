import pandas as pd
import plotly.express as px
import streamlit as st
from utils import data_gap, load, page_header  # also puts src/ on sys.path
from soccer_story.finances import RATIOS

page_header("💶 La Liga club finances", "Ratios from the clubs' published annual accounts (seasons end 30 June)")

fin = load("laliga_finances.csv")
# Revenue / financial debt. Blank when financial debt is missing or zero, never filled with liabilities.
_debt = fin["financial_debt"].where(fin["financial_debt"] != 0)
fin["revenue_to_financial_debt"] = fin["revenue"] / _debt
BASIS_REVENUE = "Revenue"
BASIS_GROSS = "Gross revenue incl. player sales"
basis = st.radio("Revenue basis", [BASIS_REVENUE, BASIS_GROSS], horizontal=True, key="revenue_basis",
                 help="Revenue = importe neto de la cifra de negocios. Gross revenue incl. player sales = revenue + "
                      "player-trading result (deterioro y resultado por enajenaciones del inmovilizado), gains only: "
                      "a net loss on disposals is not deducted.")
gross = basis == BASIS_GROSS
basis_word = "gross revenue incl. player sales" if gross else "revenue"
c1, c2, c3 = st.columns([1, 1, 2])
seasons = sorted(fin.season.unique(), reverse=True)
season = c1.selectbox("Season", seasons, index=seasons.index("2024-25") if "2024-25" in seasons else 0)
divs = sorted(fin.division.unique())
div = c2.multiselect("Division that season", divs, default=[x for x in divs if x == "Primera"] or divs)
# Rank by: the existing ratios, then every Club over time metric that is not already one of them.
# option id -> (label, column, format, sort).  format: pct, x, eur (€k).
# sort: "ratio" keeps the ratio's higher-is-better rule; "desc" = largest first (euro amounts).
RANK_OPTIONS = {}  # filled below, once the revenue basis is known
TIME_METRICS_BASE = {  # same list and order as Club over time (label: (column, format))
    "Revenue (€k)": ("revenue", "eur"),
    "Gross revenue incl. player sales (€k)": ("gross_revenue", "eur"),
    "Wages / staff costs (€k)": ("wages", "eur"),
    "Wages / Revenue": ("wages_to_revenue", "pct"),
    "Wages / Gross revenue incl. player sales": ("wages_to_gross", "pct"),
    "Player-trading result (€k)": ("player_trading_result", "eur"),
    "Matchday revenue (€k)": ("matchday_rev", "eur"),
    "Matchday share": ("matchday_share", "pct"),
    "Competitions (incl. UEFA) revenue (€k)": ("competitions_rev", "eur"),
    "Competitions (incl. UEFA) share": ("competitions_share", "pct"),
    "TV revenue (€k)": ("tv_rev", "eur"),
    "TV share": ("tv_share", "pct"),
    "Commercial revenue (€k)": ("commercial_rev", "eur"),
    "Commercial share": ("commercial_share", "pct"),
    "EBITDA (€k)": ("ebitda", "eur"),
    "Operating profit (€k)": ("operating_profit", "eur"),
    "Net profit (€k)": ("net_profit", "eur"),
    "Net profit margin": ("net_profit_margin", "pct"),
    "Total assets (€k)": ("total_assets", "eur"),
    "Total liabilities (€k)": ("total_liabilities", "eur"),
    "Debt ratio (liabilities / assets)": ("debt_ratio", "pct"),
    "Financial debt (€k)": ("financial_debt", "eur"),
    "Revenue / Financial debt": ("revenue_to_financial_debt", "x"),
    "Financial debt, or total liabilities where not disclosed (€k)": ("debt_or_liabilities", "eur"),
    "Cash & equivalents (€k)": ("cash", "eur"),
    "Net debt (financial debt − cash) (€k)": ("net_debt", "eur"),
    "Borrowings incl. transfer debts (€k)": ("borrowings", "eur"),
    "EBITDA / Debt": ("ebitda_to_debt", "x"),
    "Finance costs (€k)": ("finance_costs", "eur"),
    "EBITDA / Interest": ("ebitda_to_interest", "x"),
    "Depreciation & amortisation (€k)": ("d_and_a", "eur"),
}
TIME_METRICS_BASE = {k: v for k, v in TIME_METRICS_BASE.items() if v[0] in fin.columns}
d = fin[(fin.season == season) & (fin.division.isin(div))].copy()

GROSS_MAP = {  # revenue-based ratio -> its gross-revenue version
    "wages_to_revenue": "wages_to_gross",
    "net_profit_margin": "net_profit_margin_gross",
    "ebitda_margin": "ebitda_margin_gross",
    "tv_share": "tv_share_gross",
    "matchday_share": "matchday_share_gross",
    "competitions_share": "competitions_share_gross",
    "commercial_share": "commercial_share_gross",
}

for k, (lab, _f, _hb) in RATIOS.items():
    RANK_OPTIONS[k] = (lab, k, "pct" if k not in ("ebitda_to_debt", "ebitda_to_interest") else "x", "ratio")
_rank_cols = set(RATIOS)  # a gross-basis variant (e.g. wages_to_gross) is its own Club over time metric on the revenue basis
for lab, (col, fmt) in TIME_METRICS_BASE.items():
    if col in _rank_cols:
        continue  # already a Rank by ratio (possibly under its gross-basis column)
    if col in GROSS_MAP.values() and gross:
        continue  # e.g. Wages / Gross: on the gross basis the Wages / Revenue option already uses it
    RANK_OPTIONS["time:" + col] = (lab, col, fmt, "ratio" if col in GROSS_MAP.values() else "desc")
metric = c3.selectbox("Rank by", list(RANK_OPTIONS), format_func=lambda k: RANK_OPTIONS[k][0], key="rank_by")
if metric not in RANK_OPTIONS:  # e.g. Wages / Gross chosen, then the basis switched to gross
    metric = next(iter(RANK_OPTIONS))

if d.empty:
    data_gap("no club accounts for this selection.")
    st.stop()

is_ratio = metric in RATIOS
_, mkey, mfmt, msort = RANK_OPTIONS[metric]
if is_ratio:
    label, formula, higher_better = RATIOS[metric]
else:
    label, formula, higher_better = RANK_OPTIONS[metric][0], None, False if msort == "ratio" else None
if gross and metric in GROSS_MAP:
    mkey = GROSS_MAP[metric]
    label = label.replace("/ Revenue", "/ Gross revenue incl. player sales")
    formula = formula.replace("/ revenue", "/ gross revenue incl. player sales")
pct = mfmt == "pct"
r = d.dropna(subset=[mkey]).sort_values(mkey, ascending=not (higher_better is not False))
def _rank_text(v):
    return f"{v:.0%}" if mfmt == "pct" else (f"{v:.2f}x" if mfmt == "x" else f"{v:,.0f} €k")
fig = px.bar(r, x=mkey, y="club", orientation="h", text=r[mkey].map(_rank_text),
             color="extraction", color_discrete_map={"text": "#1f77b4", "ocr": "#ff7f0e"},
             title=f"{label} ({formula}), {season}" if formula else f"{label}, {season}",
             labels={mkey: label, "club": "", "extraction": "Source"})
fig.update_yaxes(categoryorder="array", categoryarray=r.club.tolist()[::-1])
if pct:
    fig.update_xaxes(tickformat=".0%")
elif mfmt == "eur":
    fig.update_xaxes(tickformat=",.0f", ticksuffix=" €k")
st.plotly_chart(fig, use_container_width=True)
missing = sorted(set(d.club) - set(r.club))
st.caption(f"Revenue basis: {basis}." + (" Gross basis = revenue + player-trading result, gains only (net disposal losses are not deducted)." if gross else ""))
if missing:
    st.caption(f"Not shown (figure not available): {', '.join(missing)}")
if mkey in ("tv_rev", "tv_share", "tv_share_gross") and "FC Barcelona" in set(d.club):
    st.caption("FC Barcelona books UEFA Champions League income inside TV rights. The accounts do not show that UEFA amount separately, so it stays in Barcelona's TV figure.")

gaps = fin[fin.competitions_rev.isna()] if "competitions_rev" in fin else fin
if len(gaps):
    data_gap("competitions figure missing for: " + ", ".join(gaps.club + " " + gaps.season)
             + ". Their competitions share is blank and their matchday share may still include competitions.")
else:
    st.caption(f"Competitions (incl. UEFA) figure available for all {len(fin)} club-seasons.")

st.subheader("All ratios")
cols = [GROSS_MAP.get(k, k) if gross else k for k in RATIOS]
names = {c: RATIOS[k][0] for k, c in zip(RATIOS, cols)}
if gross:
    names = {c: n.replace("/ Revenue", "/ Gross revenue incl. player sales") for c, n in names.items()}
cfg = {c: st.column_config.NumberColumn(names[c], format="percent" if k not in ("ebitda_to_debt", "ebitda_to_interest") else "%.2fx")
       for k, c in zip(RATIOS, cols)}
cfg.update({"revenue": st.column_config.NumberColumn("Revenue (€k)", format="%,.0f"),
            "player_trading_result": st.column_config.NumberColumn("Player-trading result (€k)", format="%,.0f"),
            "gross_revenue": st.column_config.NumberColumn("Gross revenue incl. player sales (€k)", format="%,.0f"),
            "net_profit": st.column_config.NumberColumn("Net profit (€k)", format="%,.0f"),
            "ebitda": st.column_config.NumberColumn("EBITDA (€k)", format="%,.0f")})
st.dataframe(d[["club", "division", "revenue", "player_trading_result", "gross_revenue", "net_profit", "ebitda"] + cols]
             .sort_values("revenue", ascending=False),
             hide_index=True, use_container_width=True, column_config=cfg)

st.subheader("Revenue mix")
streams = {"tv_share": "TV", "matchday_share": "Matchday", "competitions_share": "Competitions (incl. UEFA)",
           "commercial_share": "Commercial", "other_share": "Other"}
if gross:
    streams = {k + "_gross": v for k, v in streams.items()}
    streams["player_trading_share_gross"] = "Player sales (gains)"
# Some clubs' revenue split (e.g. Villarreal's LaLiga-format note) adds up to slightly more than
# accounting revenue, which made "Other" negative and drew the bar backwards. For the chart, scale
# those clubs' parts down proportionally so the bar always runs from 0 to 100% of revenue.
sfx = "_gross" if gross else ""
parts = [f"tv_share{sfx}", f"matchday_share{sfx}", f"competitions_share{sfx}", f"commercial_share{sfx}"]
need = parts + ([f"other_share{sfx}", "player_trading_share_gross"] if gross else [])
mx = d.dropna(subset=need).copy()
mx[f"other_share{sfx}"] = mx[f"other_share{sfx}"].clip(lower=0)
extra = ["player_trading_share_gross"] if gross else []
tot = mx[parts + [f"other_share{sfx}"] + extra].sum(axis=1)
scaled = tot > 1 + 1e-6
for c in parts + [f"other_share{sfx}"] + extra:
    mx.loc[scaled, c] = mx.loc[scaled, c] / tot[scaled]
mix = mx.melt(id_vars="club", value_vars=list(streams), var_name="stream", value_name="share")
mix_scaled = mx.loc[scaled, "club"].tolist()
mix["stream"] = mix.stream.map(streams)
fig2 = px.bar(mix, x="share", y="club", color="stream", orientation="h", barmode="relative",
              category_orders={"stream": list(streams.values())},
              color_discrete_map={"TV": "#1f77b4", "Matchday": "#2ca02c", "Competitions (incl. UEFA)": "#9467bd",
                                  "Commercial": "#ff7f0e", "Other": "#7f7f7f", "Player sales (gains)": "#d62728"},
              labels={"share": f"Share of {basis_word}", "club": ""})
fig2.update_xaxes(tickformat=".0%")
st.plotly_chart(fig2, use_container_width=True)
if gross:
    st.caption("Gross basis: each stream is divided by revenue + player-trading gains, and player-trading gains are shown "
               "as their own slice. Clubs without a player-trading figure are left out.")
st.caption("Matchday = ticketing + season tickets/members (+ stadium/VIP where reported). Competitions (incl. UEFA) = "
           "ingresos por competiciones: UEFA and other competition money, cups, friendlies. "
           "Other = revenue minus TV, matchday, competitions and commercial. UEFA money that a club books under "
           "broadcasting (Villarreal's 'Competiciones Europeas (market pool)') is moved into Competitions (incl. UEFA). "
           "FC Barcelona books UEFA Champions League income inside TV rights; the accounts do not show that UEFA amount "
           "separately, so it stays in TV and is not moved. "
           "Clubs missing a part of the split are left out."
           + (f" Scaled to 100% of revenue (their split adds up to slightly more than accounting revenue): "
              f"{', '.join(mix_scaled)}." if mix_scaled else ""))

st.subheader("Club over time")
TIME_METRICS = dict(TIME_METRICS_BASE)  # label: (column, format)  format: eur (€k), pct, x

if gross:  # revenue-based ratios follow the basis toggle
    TIME_GROSS = {"Wages / Revenue": ("Wages / Gross revenue incl. player sales", "wages_to_gross"),
                  "Net profit margin": ("Net profit margin (gross basis)", "net_profit_margin_gross"),
                  "Matchday share": ("Matchday share (gross basis)", "matchday_share_gross"),
                  "Competitions (incl. UEFA) share": ("Competitions (incl. UEFA) share (gross basis)", "competitions_share_gross"),
                  "TV share": ("TV share (gross basis)", "tv_share_gross"),
                  "Commercial share": ("Commercial share (gross basis)", "commercial_share_gross")}
    TIME_METRICS = {(TIME_GROSS[k][0] if k in TIME_GROSS else k): ((TIME_GROSS[k][1] if k in TIME_GROSS else v[0]), v[1])
                    for k, v in TIME_METRICS.items()}
t1, t2 = st.columns(2)
club = t1.selectbox("Club", sorted(fin.club.unique()),
                    index=sorted(fin.club.unique()).index("Real Betis") if "Real Betis" in set(fin.club) else 0,
                    key="time_club")
metric_t = t2.selectbox("Metric", list(TIME_METRICS), key="time_metric")
mcol, mfmt = TIME_METRICS[metric_t]
cd = fin[fin.club == club].sort_values("season")
series = cd.dropna(subset=[mcol]).copy()
fallback_used = False
if mcol == "debt_or_liabilities" and not series.empty:
    series["shown_as"] = series["debt_is_liabilities_fallback"].map(
        {True: "Total liabilities (financial debt not disclosed)", False: "Financial debt"})
    fallback_used = bool(series["debt_is_liabilities_fallback"].any())
if series.empty:
    st.caption(f"{metric_t} is not available for {club}.")
else:
    txt = series[mcol].map(lambda v: f"{v:,.0f}" if mfmt == "eur" else (f"{v:.1%}" if mfmt == "pct" else f"{v:.2f}x"))
    if mcol == "debt_or_liabilities":
        figt = px.bar(series, x="season", y=mcol, text=txt, color="shown_as",
                      pattern_shape="shown_as",
                      pattern_shape_map={"Financial debt": "",
                                         "Total liabilities (financial debt not disclosed)": "/"},
                      color_discrete_map={"Financial debt": "#1f77b4",
                                          "Total liabilities (financial debt not disclosed)": "#bbbbbb"},
                      title=f"{club}: {metric_t} by season",
                      labels={mcol: metric_t, "season": "Season", "shown_as": ""})
    else:
        figt = px.bar(series, x="season", y=mcol, text=txt, color="division",
                      title=f"{club}: {metric_t} by season",
                      labels={mcol: metric_t, "season": "Season", "division": "Division"})
    figt.update_traces(textposition="outside")
    # every season from the club's first to its last, so a season with no accounts shows as an empty slot
    y0, y1 = int(cd.season.min()[:4]), int(cd.season.max()[:4])
    all_seasons = [f"{y}-{str(y + 1)[2:]}" for y in range(y0, y1 + 1)]
    figt.update_xaxes(type="category", categoryorder="array", categoryarray=all_seasons, range=[-0.5, len(all_seasons) - 0.5])
    if mfmt == "pct":
        figt.update_yaxes(tickformat=".0%")
    st.plotly_chart(figt, use_container_width=True)
    if fallback_used:
        st.caption("Hatched grey bars: liabilities used where financial debt not disclosed.")
    st.caption(f"{len(cd)} season(s) available for {club}: {', '.join(sorted(cd.season))}.")
    no_accounts = [x for x in all_seasons if x not in set(cd.season)]
    if no_accounts:
        st.caption(f"No accounts in the folder for: {', '.join(no_accounts)} (shown as an empty slot, not a zero).")
    missing_t = sorted(set(cd.season) - set(series.season))
    if missing_t:
        st.caption(f"Not available for: {', '.join(missing_t)}")
    st.caption("Financial debt = bank loans, bonds, stadium financing and LaLiga/CVC participative loans (long + short term), "
               "excluding transfer, staff and trade payables. Net debt = financial debt − cash. "
               "Blank where the accounts' split could not be established (Espanyol 2022-23 on, Real Zaragoza) "
               "or no balance sheet is available (FC Barcelona 2017-18).")
    if club == "FC Barcelona":
        st.info("FC Barcelona books UEFA Champions League income inside TV rights (ingresos por retransmisiones y "
                "derechos televisivos). The accounts do not disclose that UEFA amount separately, so it has not been "
                "moved out of TV into Competitions (incl. UEFA). Barcelona's competitions figure is only amistosos y otros.")
    if club == "Villarreal CF":
        st.info("Villarreal 2024-25: wages (€114.1m) exceed revenue (€95.4m), so wages/revenue is 119.5%, yet the club "
                "made a net profit of €13.7m. Both figures match the P&L (p. 10). The profit comes from player sales: "
                "'deterioro y resultado por enajenaciones del inmovilizado' was +€92.7m, booked outside revenue. "
                "Counting those gains, wages / (revenue + player-trading gains) is 60.6%. "
                "2023-24 was a loss (€14.1m), not a profit.")
notes = cd[["season", "source_file", "extraction", "notes"]]
st.dataframe(notes, hide_index=True, use_container_width=True)

data_gap("accounts are extracted for 12 clubs (Real Madrid, Barcelona, Atlético, Athletic, Betis, Celta, Sevilla, "
         "Valencia, Villarreal, Espanyol, plus Segunda sides Málaga and Zaragoza), back to 2017-18 where the PDFs allow. Gaps: Betis 2017-18, Celta 2021-22, "
         "Espanyol 2020-21 and 2021-22, Valencia before 2021-22, Villarreal 2019-20 to 2022-23, Zaragoza before 2020-21 and "
         "Málaga before 2023-24 (no accounts in the folder). Athletic 2017-18 and 2018-19 come from a university thesis "
         "that reproduces the accounts; some older Betis and Celta rows are consolidated group figures (see the notes table). Missing clubs: "
         "Real Sociedad (only scanned 4-page summaries, not OCR'd), Levante (2024-25 file has no statements in its text layer), "
         "Girona, Rayo, Osasuna, Mallorca, Getafe, Alavés and the other clubs whose accounts aren't in the folder. "
         "Orange bars come from OCR and should be checked against the PDF.")
with st.expander("Definitions"):
    st.markdown("""
- **Revenue**: *importe neto de la cifra de negocios* (net turnover). Player-sale profits are excluded.
- **Matchday**: ticketing + members/season tickets (*abonados y socios*, *taquilla*; + stadium/VIP/events where reported). Competition money is no longer included.
- **Competitions (incl. UEFA)**: *ingresos por competiciones* (UEFA and other competition distributions, domestic cups, friendlies). Most clubs do not show UEFA on its own line, so it stays inside this ratio. FC Barcelona books ticketing and hospitality inside its competitions line; for Barça those stay in matchday.
- **Other** (revenue mix) = revenue − TV − matchday − competitions − commercial.
- **FC Barcelona**: UEFA Champions League income is booked inside TV rights. Unlike Villarreal, the accounts do not show that UEFA amount separately, so it stays in TV and is not moved to Competitions (incl. UEFA). Barcelona's competitions figure is only *amistosos y otros*.
- **Villarreal**: the UEFA market pool booked under *retransmisión* (€1.6m in 2024-25, €20.4m in 2023-24) is moved to Competitions (incl. UEFA). In 2017-18 and 2018-19 its UEFA income was booked under competitions, so nothing is moved. Its split comes from the LaLiga-format note, which adds up to a bit more than accounting turnover, so in the revenue-mix chart its parts are scaled down proportionally to 100% of revenue.
- **TV**: *ingresos por retransmisión*. **Commercial**: *comercialización + publicidad / marketing*.
- **EBITDA** = operating result + depreciation & amortisation (includes player-trading profits booked in operating result).
- **Financial debt** = bank loans, bonds/obligaciones, stadium financing or securitisation, LaLiga/CVC participative loans and group loans, long + short term. Excludes transfer payables, staff payables, trade creditors, deposits, derivatives and provisions.
- **Net debt** = financial debt − cash & equivalents (*efectivo*). Negative means net cash.
- **Borrowings incl. transfer debts** = *deudas a largo plazo + deudas a corto plazo*, used for EBITDA/Debt. For several clubs this includes debts with other clubs for transfers.
- **Total liabilities** = *pasivo no corriente + pasivo corriente*, kept as a separate metric.
- **Wages** = *gastos de personal* (total personnel expenses from the P&L: sporting and non-sporting staff, social security; excludes amortisation).
- **Player-trading result** = *deterioro y resultado por enajenaciones del inmovilizado* from the P&L (net result on sales of players and other fixed assets, after impairments). Sevilla reports player sales separately from 2023-24 (*resultados procedentes del traspaso de jugadores*); that line plus its small disposal line is used. Its earlier accounts use the standard line.
- **Gross revenue incl. player sales** = revenue + player-trading result, **gains only**: if the net player-trading result is a loss, nothing is added and the loss is not deducted. Three club-seasons have a net player-trading loss (FC Barcelona 2020-21, Espanyol 2022-23, Real Zaragoza 2021-22); on the gross basis they show revenue only.
- **Revenue basis** toggle: switches the denominator of wages/revenue, net profit margin, EBITDA/revenue and the revenue-mix shares (the mix then adds a "Player sales (gains)" slice), and the same ratios in Club over time. EBITDA/Debt and EBITDA/Interest do not divide by revenue, so they do not change. Player-sale profits are not part of revenue, so a club can have wages above revenue and still be profitable.
- **Debt ratio** = total liabilities / total assets (above 100% means negative equity).
- **Revenue / Financial debt** = revenue / financial debt. Blank where financial debt is not disclosed or is zero (division by zero). Total liabilities are not used as a substitute.
- **Interest** = *gastos financieros*.
""")
