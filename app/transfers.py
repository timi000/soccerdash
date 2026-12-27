import pandas as pd
import plotly.express as px
import streamlit as st
from utils import add_crest_and_link_columns, data_gap, eur_m, load, load_json, page_header, table_height

page_header("💸 Transfer spending", "Transfer fees paid and received per club and league, 1992-93 → 2026-27")

t = load("transfer_totals.csv").copy()
crests = load_json("club_crests.json")
t["net_eur"] = t.income_eur - t.expenditure_eur
t["net_spend_eur"] = t.expenditure_eur - t.income_eur  # paid minus received: positive = net spender
t["season_label"] = t.season.astype(str) + "-" + (t.season + 1).astype(str).str[-2:]
from soccer_story.club_names import TRANSFER_COMPETITION_TO_LEAGUE, league_sort_key  # noqa: E402

comps = sorted(t.competition.unique(), key=lambda c: league_sort_key(TRANSFER_COMPETITION_TO_LEAGUE.get(c, c)))
c1, c2, c3 = st.columns([1, 2, 1.3])
ALL = "All leagues"
comp = c1.selectbox("League", [ALL] + comps, index=1 + (comps.index("LaLiga") if "LaLiga" in comps else 0), key="transfers_league")
all_leagues = comp == ALL
lt = t if all_leagues else t[t.competition == comp]
yrs = sorted(lt.season.unique())
rng = c2.select_slider("Seasons (start year)", options=yrs, value=(max(yrs[0], yrs[-1] - 9), yrs[-1]))
view = c3.radio("Rank by", ["Spent", "Received", "Net"], horizontal=True, key="transfers_view")
d = lt[(lt.season >= rng[0]) & (lt.season <= rng[1])]

m1, m2, m3 = st.columns(3)
m1.metric("Spent", eur_m(d.expenditure_eur.sum()))
m2.metric("Received", eur_m(d.income_eur.sum()))
m3.metric("Net spend (paid − received)", eur_m(d.net_spend_eur.sum()))


def fmt(v: float) -> str:
    sign = "−" if v < 0 else ""
    return f"{sign}€{abs(v) / 1e6:,.0f}m"


keys = ["club", "competition"] if all_leagues else ["club"]
agg = d.groupby(keys)[["expenditure_eur", "income_eur", "net_eur", "net_spend_eur", "arrivals", "departures"]].sum()
n_top = 30 if all_leagues else 20
scope = f"across all {d.competition.nunique()} leagues" if all_leagues else comp
period = f"{rng[0]}-{rng[1] + 1}"
if view == "Spent":
    col, title = "expenditure_eur", f"Top spenders {scope}, {period} (fees paid)"
elif view == "Received":
    col, title = "income_eur", f"Top earners from sales {scope}, {period} (fees received)"
else:
    col = "net_spend_eur"
    title = f"Biggest net spenders and net sellers {scope}, {period} (net spend = paid − received)"
def clubs_in_spent_or_received(frame: pd.DataFrame, n: int) -> pd.DataFrame:
    """Clubs shown in the Spent ranking or the Received ranking, ordered by net spend."""
    spent_idx = frame.sort_values("expenditure_eur", ascending=False).head(n).index
    received_idx = frame.sort_values("income_eur", ascending=False).head(n).index
    shown = spent_idx.union(received_idx)
    return frame.loc[shown].sort_values("net_spend_eur", ascending=False)


if view == "Net" and all_leagues:
    # Top 30 spenders and top 30 receivers within each league, then every club in either list.
    parts = []
    for _, g in agg.groupby(level="competition"):
        parts.append(clubs_in_spent_or_received(g, 30))
    top = pd.concat(parts).sort_values(col, ascending=False).reset_index()
elif view == "Net":
    top = clubs_in_spent_or_received(agg, n_top).reset_index()
else:
    top = agg.sort_values(col, ascending=False).head(n_top).reset_index()
top["label"] = top.club + " (" + top.competition + ")" if all_leagues else top.club
plot = top.iloc[::-1]
text = plot[col].map(fmt)

if view == "Net":
    plot = plot.assign(side=plot.net_spend_eur.map(lambda v: "Net seller (received more than paid)" if v < 0
                                                   else "Net spender (paid more than received)"))
    fig = px.bar(plot, x=col, y="label", orientation="h", color="side", text=text,
                 color_discrete_map={"Net spender (paid more than received)": "#d62728",
                                     "Net seller (received more than paid)": "#2ca02c"},
                 title=title, labels={col: "Net spend, EUR (positive = paid more than received)", "label": "", "side": ""})
    fig.add_vline(x=0, line_color="#444")
    fig.update_layout(legend=dict(orientation="h", y=-0.08))
elif all_leagues:
    # one bar per club-league, coloured by league
    fig = px.bar(plot, x=col, y="label", orientation="h", color=plot.competition, text=text,
                 title=title, labels={col: "EUR", "label": "", "competition": "League"})
else:
    fig = px.bar(plot, x=col, y="label", orientation="h", text=text, title=title, labels={col: "EUR", "label": ""})
    fig.update_traces(marker_color="#1f77b4" if view == "Spent" else "#ff7f0e")
fig.update_yaxes(categoryorder="array", categoryarray=top.label.tolist()[::-1])
if view == "Net" and all_leagues:
    fig.update_layout(height=max(850, 22 * len(top) + 160))
else:
    fig.update_layout(height=850 if all_leagues else 650)
if all_leagues:
    st.caption("A club that played in more than one league in the selected seasons (promotion or relegation) is listed "
               "once per league, counting only the seasons it spent in that league.")
if view == "Net":
    if all_leagues:
        st.caption("**Net spend = fees paid − fees received.** A positive bar (red) is a net spender; a negative bar "
                   "(green) is a net seller. For each league, the chart includes every club in that league's top 30 "
                   "by fees paid or top 30 by fees received.")
    else:
        st.caption("**Net spend = fees paid − fees received.** A positive bar (red) is a net spender; a negative bar "
                   "(green) is a net seller. The chart includes every club shown in Spent or Received.")
st.plotly_chart(fig, use_container_width=True)

per = lt.groupby(["season_label", "competition"] if all_leagues else ["season_label"])[["expenditure_eur", "income_eur"]].sum().reset_index()
if all_leagues:
    line = px.line(per, x="season_label", y="expenditure_eur", color="competition", markers=True,
                   title="Total spent per season, by league", labels={"expenditure_eur": "EUR", "season_label": "", "competition": "League"})
else:
    line = px.line(per, x="season_label", y=["expenditure_eur", "income_eur"], markers=True,
                   title=f"{comp}: total spent and received per season", labels={"value": "EUR", "season_label": "", "variable": ""})
st.plotly_chart(line, use_container_width=True)
with st.expander("Club table"):
    sort_col = {"Spent": "expenditure_eur", "Received": "income_eur", "Net": "net_spend_eur"}[view]
    club_tbl = agg.sort_values(sort_col, ascending=False).reset_index()
    club_tbl_view, tr_crest_cfg = add_crest_and_link_columns(
        club_tbl, "club", "competition" if all_leagues else comp, crests
    )
    st.dataframe(
        club_tbl_view,
        hide_index=True,
        use_container_width=True,
        height=table_height(len(club_tbl_view), max_rows=30),
        column_config={
            **tr_crest_cfg,
            "club": st.column_config.TextColumn("Club"),
            "competition": st.column_config.TextColumn("League"),
            "expenditure_eur": st.column_config.NumberColumn("Spent", format="€%d"),
            "income_eur": st.column_config.NumberColumn("Received", format="€%d"),
            "net_eur": st.column_config.NumberColumn("Net received (received − paid)", format="€%d"),
            "net_spend_eur": st.column_config.NumberColumn("Net spend (paid − received)", format="€%d"),
        },
    )
st.caption("Source: Transfermarkt league transfer pages, collected by your own footballdb pipeline (club_transfer_totals, "
           "backup of 25 Oct 2026). Seasons are labelled by start year in the filter.")
data_gap("Transfermarkt blocks scripted requests from the build server, so this is a snapshot: the 2026-27 season is "
         "as of Oct 2026, and fees Transfermarkt lists as undisclosed count as zero.")
