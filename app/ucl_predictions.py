import pandas as pd
import plotly.express as px
import streamlit as st
from utils import data_gap, eur_m, load, page_header

page_header("🔮 UCL 2026-27 predictions", "Every league-phase club: where they stand and how far they are likely to go")

pred = load("ucl_2026_27_predictions.csv")
matches = load("ucl_2026_27_matches.csv")
played = matches[matches.status == "FINISHED"]
left = matches[matches.status != "FINISHED"]
as_of = pd.to_datetime(pred.as_of_utc.iloc[0]).tz_convert("Europe/Madrid")
st.caption(f"Real results from UEFA's public match feed: {len(played)} of {len(matches)} league-phase games played "
           f"(matchdays 1-{played.matchday.max()}), last result {as_of:%d %b %Y}. "
           f"{len(left)} games left, simulated {int(pred.sims.iloc[0]):,} times.")

top = pred.head(5)
cols = st.columns(5)
for c, row in zip(cols, top.itertuples()):
    c.metric(row.team, f"{row.p_win:.1%}", f"{int(row.current_points)} pts now", delta_color="off")


# ---------------------------------------------------------------- club view
from soccer_story.ucl import add_value_pillar, season_money_if_table_ended
from utils import PROCESSED, ROOT

st.subheader("Club view")
stand = load("ucl_2026_27_standings.csv")
vp_dir = ROOT / "data" / "raw" / "ucl_uefa_reports"
vp = None
if (vp_dir / "ucl_2026_27_value_pillar_footballdb.csv").exists():
    vp = add_value_pillar(season_money_if_table_ended(stand), vp_dir).set_index("team")
sims_file = PROCESSED / "ucl_2026_27_prize_sims.csv.gz"
sims = pd.read_csv(sims_file) if sims_file.exists() else None

order = pred.sort_values("current_rank").team.tolist()
default = next((c for c in order if "betis" in c.lower()), order[0])
club = st.selectbox("Club", order, index=order.index(default), key="pred_club")
c = pred[pred.team == club].iloc[0]
v = float(vp.loc[club, "value_pillar_est"]) if vp is not None and club in vp.index else float("nan")

k = st.columns(5)
k[0].metric("Position now", f"{int(c.current_rank)}", f"{int(c.current_points)} pts, GD {int(c.gd):+d}", delta_color="off")
k[1].metric("Projected points", f"{c.proj_points:.1f}", f"proj. rank {c.proj_rank:.1f}", delta_color="off")
k[2].metric("Chance of top 8", f"{c.p_top8:.1%}", f"play-off {c.p_playoff:.1%}", delta_color="off")
k[3].metric("Chance of winning", f"{c.p_win:.1%}", f"reach final {c.p_final:.1%}", delta_color="off")
k[4].metric("Expected prize money", eur_m(c.exp_prize_eur + (0 if pd.isna(v) else v)),
            f"fixed {eur_m(c.exp_prize_eur)} + value pillar {eur_m(v)} (est.)", delta_color="off")

g1, g2 = st.columns(2)
funnel = pd.DataFrame({
    "outcome": ["Top 8", "Play-off (9-24)", "Eliminated (25-36)", "Reach R16", "Reach QF", "Reach SF", "Reach final", "Win"],
    "p": [c.p_top8, c.p_playoff, c.p_eliminated, c.p_r16, c.p_qf, c.p_sf, c.p_final, c.p_win]})
ff = px.bar(funnel, x="p", y="outcome", orientation="h", text=funnel.p.map("{:.1%}".format),
            title=f"{club}: chances by outcome", labels={"p": "", "outcome": ""})
ff.update_yaxes(autorange="reversed"); ff.update_xaxes(tickformat=".0%", range=[0, 1.08])
g1.plotly_chart(ff, use_container_width=True)

if sims is not None and club in sims.columns:
    dist = sims[club] + (0 if pd.isna(v) else v)
    hh = px.histogram(dist / 1e6, nbins=40, title=f"{club}: simulated prize money (fixed + value pillar est.)",
                      labels={"value": "EUR million"})
    hh.update_layout(showlegend=False, yaxis_title="Simulations")
    hh.add_vline(x=dist.mean() / 1e6, line_dash="dash", annotation_text=f"mean €{dist.mean() / 1e6:.1f}m")
    g2.plotly_chart(hh, use_container_width=True)
    q = dist.quantile([0.1, 0.5, 0.9])
    g2.caption(f"10th percentile €{q.iloc[0] / 1e6:.1f}m · median €{q.iloc[1] / 1e6:.1f}m · 90th percentile €{q.iloc[2] / 1e6:.1f}m. "
               "The steps come from the fixed knockout fees.")
else:
    g2.info("Simulated prize-money outcomes are not cached. Run 'python scripts/build_data.py --only ucl_predictions'.")

if vp is not None and club in vp.index:
    br = vp.loc[club]
    st.caption(f"**{club} money so far:** {eur_m(br.earned_so_far)} fixed payments + value pillar "
               f"{eur_m(br.value_europe_est)} (European part) + {eur_m(br.value_non_europe_est)} (non-European part) = "
               f"**{eur_m(br.earned_so_far_incl_value)}**. Expected prize money above = average fixed payments over the "
               "simulations + the same estimated value pillar (UEFA circular 32/2025 share values and the footballdb "
               "value-pillar rankings; see the UCL money page).")

st.subheader("All 36 clubs")

view = st.radio("Sort by", ["Win probability", "Current table", "Projected points"], horizontal=True)
key = {"Win probability": ("p_win", False), "Current table": ("current_rank", True), "Projected points": ("proj_points", False)}[view]
tab = pred.sort_values(key[0], ascending=key[1]).copy()
pct = ["p_top8", "p_playoff", "p_eliminated", "p_r16", "p_qf", "p_sf", "p_final", "p_win"]
for c in pct:
    tab[c] = tab[c] * 100
tab["value_pillar_est"] = tab.team.map(vp.value_pillar_est) if vp is not None else float("nan")
tab["exp_prize_incl_value"] = tab.exp_prize_eur + tab.value_pillar_est.fillna(0)
show = tab[["current_rank", "team", "country", "played", "current_points", "gd", "proj_points", "proj_rank"] + pct
           + ["exp_prize_eur", "value_pillar_est", "exp_prize_incl_value"]]
cfg = {c: st.column_config.ProgressColumn(lbl, format="%.1f%%", min_value=0, max_value=100) for c, lbl in zip(pct, [
    "Top 8", "Play-off (9-24)", "Out (25-36)", "Reach R16", "Reach QF", "Reach SF", "Reach final", "Win"])}
cfg.update({
    "current_rank": st.column_config.NumberColumn("Now", format="%d"),
    "current_points": st.column_config.NumberColumn("Pts", format="%d"),
    "proj_points": st.column_config.NumberColumn("Proj. pts", format="%.1f"),
    "proj_rank": st.column_config.NumberColumn("Proj. rank", format="%.1f"),
    "exp_prize_eur": st.column_config.NumberColumn("Exp. prize money (fixed)", format="€%.0f"),
    "value_pillar_est": st.column_config.NumberColumn("Value pillar (est.)", format="€%.0f"),
    "exp_prize_incl_value": st.column_config.NumberColumn("Exp. prize money incl. value pillar", format="€%.0f"),
})
st.dataframe(show, hide_index=True, use_container_width=True, height=36 * 37, column_config=cfg)

c1, c2 = st.columns(2)
w = pred.sort_values("p_win", ascending=False).head(12)
c1.plotly_chart(px.bar(w.iloc[::-1], x="p_win", y="team", orientation="h", text=w.iloc[::-1].p_win.map("{:.1%}".format),
                       title="Chance of winning the final", labels={"p_win": "", "team": ""}).update_xaxes(tickformat=".0%"),
                use_container_width=True)
stack = pred.sort_values("proj_rank").melt(id_vars="team", value_vars=["p_top8", "p_playoff", "p_eliminated"],
                                           var_name="outcome", value_name="p")
stack["outcome"] = stack.outcome.map({"p_top8": "Top 8 (R16)", "p_playoff": "Play-off (9-24)", "p_eliminated": "Out (25-36)"})
c2.plotly_chart(px.bar(stack, x="p", y="team", color="outcome", orientation="h", title="League-phase finish",
                       labels={"p": "", "team": ""}, height=900).update_yaxes(autorange="reversed").update_xaxes(tickformat=".0%"),
                use_container_width=True)

with st.expander("Remaining league-phase fixtures"):
    st.dataframe(left[["matchday", "kickoff_utc", "home", "away"]], hide_index=True, use_container_width=True)
with st.expander("Results so far"):
    st.dataframe(played[["matchday", "home", "home_goals", "away_goals", "away"]].sort_values("matchday", ascending=False),
                 hide_index=True, use_container_width=True)

st.markdown(
    "**Model.** Each club gets an Elo rating seeded from its UEFA club coefficient and updated with this season's "
    "results; every remaining match is two Poisson goal counts driven by the rating gap plus home advantage. The rest of "
    "the league phase and the knockouts (play-off, round of 16, quarter-finals, semi-finals: two legs; final: one game) are "
    "played out 10,000 times. **Expected prize money** uses the dashboard's UEFA calculator (2024-25 fixed amounts) averaged "
    "over the simulations, plus the estimated value pillar (European part, the market-pool successor, and non-European "
    "coefficient part).")
data_gap("the bracket uses the fixed seeded paths of the 2024+ format, and the draw within each seeding pair is random. "
         "Injuries, squad changes and domestic form are not modelled. Run 'python scripts/build_data.py --only ucl_predictions' "
         "to refresh after each matchday.")
