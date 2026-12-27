import pandas as pd
import plotly.express as px
import streamlit as st
from utils import calendar_season_note, data_gap, load, page_header, sort_leagues, table_height

page_header("📈 Performance after matchday", "Who has had the best start in history? Cumulative points after any matchday")

pts = load("points_by_matchday.csv").copy()
matches = load("matches.csv")
current = pts.season.max()

two_pts = st.toggle("Historical rule: 2 points for a win", value=False,
                    help="Off: 3 points for a win in every season, so eras compare fairly. On: 2 points for a win "
                         "(the rule in most leagues until 1981-1995).")
if two_pts:
    pts["pts"] = 2 * pts["w"] + pts["d"]
# final tables under the chosen points rule (ties broken on goal difference, then goals scored)
tables = pts.sort_values("matchday").groupby(["league", "season", "team"]).tail(1)
tables = tables.sort_values(["league", "season", "pts", "gd", "gf"], ascending=[True, True, False, False, False])
tables["position"] = tables.groupby(["league", "season"]).cumcount() + 1

c1, c2, c3 = st.columns([1, 2, 1])
ALL = "All leagues"
league = c1.selectbox("League", sort_leagues(pts.league.unique()) + [ALL], index=0,
                      key="points_league")
all_leagues = league == ALL
lp = pts if all_leagues else pts[pts.league == league]
seasons = sorted(lp.season.unique())
md = c2.slider("Matchday", 1, int(lp.matchday.max()), min(14, int(lp.matchday.max())))
rng = c3.select_slider("Seasons", options=seasons, value=(seasons[0], seasons[-1]))
STATS = {  # label: (column, higher_is_better)
    "Points": ("pts", True), "Wins": ("w", True), "Draws": ("d", True), "Losses": ("l", False),
    "Goals scored": ("gf", True), "Goals conceded": ("ga", False), "Goal difference": ("gd", True),
}
c6, c7 = st.columns([2, 1])
stat = c6.selectbox("Statistic", list(STATS), index=0, key="points_stat")
scol, best_high = STATS[stat]
if stat in ("Losses", "Goals conceded"):
    fewest = c7.toggle("Fewest first", value=True, key="points_fewest",
                       help="On: fewest losses / goals conceded first. Off: most first.")
    best_high = not fewest
c4, c5 = st.columns([2, 1])
teams = c4.multiselect("Only these teams (optional)", sorted((lp.team + " (" + lp.league + ")").unique()) if all_leagues
                       else sorted(lp.team.unique()))
top_n = c5.slider("Rows", 5, 50, 20)

d = lp[(lp.matchday == md) & (lp.season >= rng[0]) & (lp.season <= rng[1])]
if teams:
    d = d[(d.team + " (" + d.league + ")").isin(teams)] if all_leagues else d[d.team.isin(teams)]
# only league-seasons that reached matchday N (a team row at MD N means it played its N-th game)
final = tables if all_leagues else tables[tables.league == league]
final = final[["league", "season", "team", "position", "pts"]].rename(columns={"position": "final_pos", "pts": "final_pts"})
d = d.merge(final, on=["league", "season", "team"], how="left")
cur_tbl = tables[tables.season == current].groupby("league").agg(n=("team", "nunique"), p=("matchday", "min"))
finished = set(cur_tbl[cur_tbl.p >= 2 * (cur_tbl.n - 1)].index)
d.loc[(d.season == current) & ~d.league.isin(finished), ["final_pos", "final_pts"]] = None  # season still running
tie = [c for c in ["pts", "gd", "gf"] if c != scol]
rank = d.sort_values([scol] + tie, ascending=[not best_high] + [False] * len(tie)).head(top_n).reset_index(drop=True)
word = "Best" if (best_high or stat == "Points") else "Worst"
if stat in ("Losses", "Goals conceded"):
    word = "Fewest" if not best_high else "Most"
stat_lbl = stat if stat != "Points" else "Points"
rank.index += 1
rank["label"] = rank.team + " " + rank.season + (" (" + rank.league + ")" if all_leagues else "")

unit = f"{stat.lower()} after matchday {md}"
if stat in ("Losses", "Goals conceded"):
    st.subheader(f"{word} {stat.lower()} after matchday {md}: " + ("all leagues" if all_leagues else league))
else:
    st.subheader(f"{word} starts by {unit}: all leagues" if all_leagues else f"{word} {league} starts by {unit}")
if all_leagues:
    fig = px.bar(rank.iloc[::-1], x=scol, y="label", orientation="h", text=scol, color=rank.iloc[::-1].league,
                 category_orders={"color": sort_leagues(rank.league.unique())},
                 labels={scol: f"{stat} after MD {md}", "label": "", "color": "League"})
    st.caption(f"Leagues in this ranking: {', '.join(sort_leagues(d.league.unique())) or 'none'}. Only teams that have played "
               f"at least {md} matches are included, so a league whose season is shorter, or still early, drops out.")
else:
    fig = px.bar(rank.iloc[::-1], x=scol, y="label", orientation="h", text=scol,
                 color=rank.iloc[::-1].final_pos.eq(1).map({True: "Won the league", False: "Did not win / in progress"}),
                 labels={scol: f"{stat} after MD {md}", "label": "", "color": ""})
fig.update_yaxes(categoryorder="array", categoryarray=rank.label.tolist()[::-1])
fig.update_layout(height=max(400, 24 * len(rank)))
st.plotly_chart(fig, use_container_width=True)
st.dataframe(rank[(["league"] if all_leagues else []) + ["season", "team", "pts", "w", "d", "l", "gf", "ga", "gd", "final_pos", "final_pts"]],
             use_container_width=True, height=table_height(len(rank), max_rows=25),
             column_config={"final_pos": st.column_config.NumberColumn("Final position", format="%d"),
                            "final_pts": st.column_config.NumberColumn("Final points", format="%d")})

calendar_season_note(pts.league.unique() if all_leagues else league)
lm = matches[(matches.season == current) & (all_leagues | (matches.league == league))]
if not lm.empty:
    played = lp[lp.season == current].groupby("team").matchday.max()
    st.caption(f"**{current} data:** {len(lm)} matches up to {pd.to_datetime(lm.date).max():%d %b %Y} "
               f"(football-data.co.uk). Teams have played {played.min()}-{played.max()} matches.")
cur = lp[(lp.season == current) & (lp.matchday == md)].sort_values("pts", ascending=False)
if not cur.empty:
    for lg in sort_leagues(cur.league.unique()):
        g = cur[cur.league == lg]
        leader = g.sort_values([scol, "gd"], ascending=[best_high, False]).iloc[0]
        hist_rank = ((d[scol] > leader[scol]) if best_high else (d[scol] < leader[scol])).sum() + 1
        status = "complete" if lg in finished else "in progress"
        st.info(f"**{current} ({status}){', ' + lg if all_leagues else ''}:** {leader.team} have {int(leader[scol])} "
                f"{stat.lower()} after MD {md}, which ranks #{hist_rank} of {len(d)} starts in the selected seasons.")

st.subheader("Race chart")
default = rank.head(5)[["league", "team", "season"]].apply(tuple, axis=1).tolist()
options = lp[["league", "team", "season"]].drop_duplicates().sort_values(["season", "team"], ascending=[False, True]).apply(tuple, axis=1).tolist()
pick = st.multiselect("Team-seasons to compare", options, default=default,
                      format_func=lambda t: f"{t[1]} {t[2]}" + (f" ({t[0]})" if all_leagues else ""))
if pick:
    sel = lp.set_index(["league", "team", "season"]).loc[pick].reset_index()
    sel["label"] = sel.team + " " + sel.season + (" (" + sel.league + ")" if all_leagues else "")
    fig2 = px.line(sel, x="matchday", y=scol, color="label", labels={scol: f"Cumulative {stat.lower()}", "label": ""})
    fig2.add_vline(x=md, line_dash="dot")
    st.plotly_chart(fig2, use_container_width=True)

lm_all = matches if all_leagues else matches[matches.league == league]
src = lm_all.groupby("source").season.agg(["min", "max"])
st.caption("Sources for " + ("all leagues" if all_leagues else league) + ": " + "; ".join(f"{k} {v['min']} → {v['max']}" for k, v in src.iterrows())
           + ". Before 1993-94 results come from jalapic/engsoccerdata (top flight only; England's top flight was the "
             "First Division before 1992). football-data.co.uk is used wherever both cover a season.")
data_gap("Bundesliga history starts in 1963-64 (when the Bundesliga began); earlier German football was regional. "
         "Eredivisie starts in 1993-94, Primeira Liga and Süper Lig in 1994-95, and Brasileirão Série A in 2012. "
         "Seasons cancelled for the World Wars are missing. Points use 3 for a win unless you switch on the historical "
         "rule above. 'Matchday N' = a team's N-th league game in date order. The current season updates when "
         "football-data.co.uk publishes new results (usually twice a week).")
