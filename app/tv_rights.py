import pandas as pd
import plotly.express as px
import streamlit as st
from utils import PROCESSED, data_gap, eur_m, page_header

page_header("📺 TV rights over time", "Domestic league TV money paid to each club, by season (seasons labelled start-end, e.g. 2024-25)")

if not (PROCESSED / "tv_rights.csv").exists():
    data_gap("data/processed/tv_rights.csv is missing. Put the raw files in data/raw/tv_rights/ and run "
             "python scripts/build_tv_rights.py.")
    st.stop()

tv = pd.read_csv(PROCESSED / "tv_rights.csv")
SOURCES = {"user_csv": "user's CSV (club_tv_money backup)", "laliga": "LaLiga distribution",
           "laliga_2025_26_image": "LaLiga 2025-26 distribution table (transcribed)",
           "premierleague": "Premier League payments", "calcioefinanza": "Calcio e Finanza",
           "fernsehgelder": "fernsehgelder.de"}
tv["source_label"] = tv.source.map(SOURCES).fillna(tv.source)

leagues = sorted(tv.league.unique(), key=lambda x: (x != "La Liga", x))
league = st.selectbox("League", leagues, index=0, key="tv_league")
lg = tv[tv.league == league]
if league == "Eredivisie":
    st.warning("The Netherlands total is identical (€61.494m) in every season 2013-14 to 2019-20, which looks like a placeholder "
               "rather than real yearly figures. Treat it as unreliable.", icon="⚠️")
y0, y1 = int(lg.season_start.min()), int(lg.season_start.max())
all_seasons = [f"{y}-{str(y + 1)[2:]}" for y in range(y0, y1 + 1)]


def season_axis(fig):
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=all_seasons,
                     range=[-0.5, len(all_seasons) - 0.5])


st.subheader("League total by season")
lg = lg.assign(m=lg.value_eur / 1e6)
tot = (lg.groupby("season").agg(total=("m", "sum"), clubs=("club", "size"),
                                source=("source_label", lambda s: ", ".join(sorted(set(s)))))
       .reset_index())
if league == "La Liga":
    tot["coverage"] = tot.clubs.map(lambda n: "Primera only" if n <= 20 else "Primera + Segunda")
else:
    tot["coverage"] = "Top division"
figl = px.bar(tot, x="season", y="total", color="coverage", text=tot.total.map(lambda v: f"{v:,.0f}"),
              hover_data={"clubs": True, "source": True},
              color_discrete_map={"Primera only": "#1f77b4", "Primera + Segunda": "#ff7f0e", "Top division": "#1f77b4"},
              title=f"{league}: total club TV money by season (€m)", labels={"total": "Total (€m)", "season": "Season", "coverage": "Clubs included"})
figl.update_traces(textposition="outside")
season_axis(figl)
st.plotly_chart(figl, use_container_width=True)
gaps = [s for s in all_seasons if s not in set(tot.season)]
st.caption(f"{league}: {len(tot)} season(s) with data, {all_seasons[0]} to {all_seasons[-1]}."
           + (f" No data for {', '.join(gaps)} (empty slot, not a zero)." if gaps else ""))
if league == "La Liga":
    prim = [x for x in tot.season if x in set(tot[tot.clubs <= 20].season)]
    both = [x for x in tot.season if x in set(tot[tot.clubs > 20].season)]
    st.caption("Coverage changes over time. Primera only (20 clubs): " + ", ".join(prim) + ". Primera + Segunda (42 clubs, "
               "Hypermotion clubs' TV money included): " + ", ".join(both) + ". Totals for the two groups are not like-for-like: "
               "the Segunda clubs' money is added on top of the Primera pot. Compare within a colour, or look at a single club.")
    st.caption("Sources: 2008-09 to 2016-17 and 2019-20 come from the user's CSV (club_tv_money backup); 2017-18, 2018-19 and "
               "2020-21 to 2024-25 are LaLiga distribution figures; 2025-26 is transcribed from LaLiga's published 2025-26 tables. "
               "A club promoted or relegated shows a much smaller (Segunda-level) amount in its Segunda seasons.")
if league != "La Liga":
    st.caption("Club TV money as in the user's backup (see sources below). Country-level TV-deal estimates (2024-27) are "
               "not club distributions and are not shown here.")
st.dataframe(tot.rename(columns={"season": "Season", "total": "Total (€m)", "clubs": "Clubs", "source": "Source",
                                 "coverage": "Clubs included"}),
             hide_index=True, use_container_width=True,
             column_config={"Total (€m)": st.column_config.NumberColumn(format="%,.2f")})

st.subheader("Club over time")
clubs = sorted(lg.club.unique())
default = {"La Liga": "Real Betis"}.get(league)
club = st.selectbox("Club", clubs, index=clubs.index(default) if default in clubs else 0, key="tv_club")
cd = lg[lg.club == club].sort_values("season_start")
figc = px.bar(cd, x="season", y="m", color="source_label", text=cd.m.map(lambda v: f"{v:,.1f}"),
              title=f"{club}: TV money by season (€m)", labels={"m": "TV money (€m)", "season": "Season", "source_label": "Source"})
figc.update_traces(textposition="outside")
season_axis(figc)
st.plotly_chart(figc, use_container_width=True)
missing = [s for s in all_seasons if s not in set(cd.season)]
st.caption(f"{len(cd)} season(s) for {club}: {', '.join(cd.season)}."
           + (f" No figure for {', '.join(missing)} (empty slot, not a zero; often a season outside the covered divisions)." if missing else ""))

st.subheader("Rundown: TV rights per club per season")
rd_clubs = sorted(lg.club.unique())
rd_seasons = [s for s in all_seasons if s in set(lg.season)]
fc, fs = st.columns(2)
# keys include the league so each league starts from "all clubs, all seasons"
pick_clubs = fc.multiselect("Clubs", rd_clubs, default=rd_clubs, key=f"tv_rundown_clubs_{league}",
                           help="Leave empty to show every club.")
pick_seasons = fs.multiselect("Seasons", rd_seasons, default=rd_seasons, key=f"tv_rundown_seasons_{league}",
                             help="Leave empty to show every season.")
# an empty multiselect is treated as "all", so the full rundown stays visible
use_clubs = pick_clubs or rd_clubs
use_seasons = pick_seasons or rd_seasons
rd = lg[lg.club.isin(use_clubs) & lg.season.isin(use_seasons)].sort_values(["club", "season_start"])
rd_cols = {"club": "Club", "season": "Season", "m": "TV money (€m)", "division": "Division", "source_label": "Source"}
if not lg.division.notna().any():
    rd_cols.pop("division")
rd_show = rd[list(rd_cols)].rename(columns=rd_cols)
if "Division" in rd_show.columns:
    rd_show["Division"] = rd_show["Division"].fillna("")  # blank where the source has no division
st.dataframe(rd_show, hide_index=True, use_container_width=True, height=min(35 * len(rd_show.index) + 38, 700),
             column_config={"TV money (€m)": st.column_config.NumberColumn(format="%,.2f")})
st.caption(f"{len(rd_show)} club-season row(s) shown for {league}: {rd.club.nunique()} club(s), {rd.season.nunique()} season(s), "
           f"total {rd.m.sum():,.2f} €m. One row per club and season that has a figure; club-seasons with no figure are not "
           "listed (missing, not zero)."
           + ("" if pick_clubs and pick_seasons else " An empty filter means all."))

# Club TV money by season: horizontal bars, clubs on the y axis, TV money (€m) on the x axis.
chart_seasons = [s for s in all_seasons if s in set(lg.season)]
cs1, _ = st.columns([1, 3])
# key includes the league so each league starts on its latest season with data
chart_season = cs1.selectbox("Season", chart_seasons, index=len(chart_seasons) - 1, key=f"tv_club_chart_season_{league}")
latest = lg[lg.season == chart_season].copy()
is_laliga_2526 = league == "La Liga" and (latest.source == "laliga_2025_26_image").any()
st.subheader(f"{chart_season} distribution by club")
for c in ["value_eur", "ingresos_sin_ajustes_eur", "obligaciones_sin_ajustes_eur", "compensacion_descenso_eur",
          "ingresos_con_compensacion_eur", "obligaciones_tras_ajustes_eur"]:
    latest[c] = latest[c] / 1e6
show = latest[["club", "club_legal_name", "division", "value_eur", "ingresos_sin_ajustes_eur", "obligaciones_sin_ajustes_eur",
               "compensacion_descenso_eur", "ingresos_con_compensacion_eur", "obligaciones_tras_ajustes_eur"]]
showd = show.sort_values("value_eur")
by_division = showd.division.notna().all()  # division is only recorded for La Liga 2025-26; never invented elsewhere
figd = px.bar(showd, x="value_eur", y="club", color="division" if by_division else None, orientation="h",
              text=showd.value_eur.map(lambda v: f"{v:,.1f}"),  # already €m
              labels={"value_eur": "TV income after Plan Impulso adjustments (€m)" if is_laliga_2526 else "TV money (€m)",
                      "club": "", "division": "Division"},
              title=f"{league} {chart_season}: TV money by club (€m)",
              color_discrete_sequence=["#1f77b4"],
              height=max(400, 22 * len(show)))
figd.update_traces(textposition="outside", cliponaxis=False)
figd.update_xaxes(range=[0, float(showd.value_eur.max()) * 1.12])  # room for the labels on the longest bars
st.plotly_chart(figd, use_container_width=True)
src_here = ", ".join(sorted(set(latest.source_label)))
st.caption(f"{len(show)} club(s) with a figure in {league} {chart_season}; clubs with no figure for this season are not shown "
           f"(missing, not zero). Source: {src_here}. Labels are €m."
           + ("" if by_division else " The source does not record a division for this season, so all bars use one colour."))
if is_laliga_2526:
    st.dataframe(show.rename(columns={"club": "Club (series name)", "club_legal_name": "Club (LaLiga table name)", "division": "Division",
                                      "value_eur": "Ingresos tras ajustes (€m, used in charts)",
                                      "ingresos_sin_ajustes_eur": "Ingresos sin ajustes (€m)",
                                      "obligaciones_sin_ajustes_eur": "Obligaciones sin ajustes (€m)",
                                      "compensacion_descenso_eur": "Compensación por descenso (€m)",
                                      "ingresos_con_compensacion_eur": "Ingresos incl. compensación (€m)",
                                      "obligaciones_tras_ajustes_eur": "Obligaciones tras ajustes (€m)"}),
                 hide_index=True, use_container_width=True, height=min(35 * len(show.index) + 38, 1500),
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in show.columns[3:].map(
                     {"value_eur": "Ingresos tras ajustes (€m, used in charts)", "ingresos_sin_ajustes_eur": "Ingresos sin ajustes (€m)",
                      "obligaciones_sin_ajustes_eur": "Obligaciones sin ajustes (€m)", "compensacion_descenso_eur": "Compensación por descenso (€m)",
                      "ingresos_con_compensacion_eur": "Ingresos incl. compensación (€m)",
                      "obligaciones_tras_ajustes_eur": "Obligaciones tras ajustes (€m)"})})
    by_div = show.groupby("division").value_eur.sum()
    st.caption("Totals used in the charts (ingresos after adjustments, €m): " + ", ".join(f"{d} {v:,.2f}" for d, v in by_div.items())
               + f", together {by_div.sum():,.2f}. LaLiga's printed combined income is 1,545.57; club sums differ by rounding only.")
    st.caption("2025-26 is transcribed from LaLiga's published distribution tables (Primera and Segunda). The charts use "
               "'Ingresos' from the table after the Plan Impulso assembly adjustments: the club's income from the "
               "distribution, before deducting obligaciones and without relegation compensation (Compensación por "
               "descenso), which are shown separately in the table above.")

st.caption("Sources: " + "; ".join(f"{v}" for k, v in SOURCES.items() if k in set(lg.source))
           + ". Figures from the user's CSV are not re-checked against an official source; some early seasons look rounded.")
