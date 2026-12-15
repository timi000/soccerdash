import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from soccer_story.ucl import KO_STAGES, STAGE_ORDER, UCLRates, estimate_current_format
from utils import data_gap, eur_m, load, page_header

page_header("🏆 Champions League money", "Prize money earned by clubs, and what a run in the competition is worth")

ucl = load("ucl_prize_money.csv").copy()
seasons = sorted(ucl.season.unique())
COMP = {"starting_fee": "Starting fee", "match_bonus": "Match bonuses", "knockout_bonus": "Knockout rounds",
        "coefficient": "Coefficient", "market_pool": "Market pool", "other": "Other/adjustments",
        "unsplit": "Total, no breakdown (UEFA report)"}
ucl["unsplit"] = ucl["total"].where(ucl["starting_fee"].isna(), 0)
ucl[list(COMP)] = ucl[list(COMP)].fillna(0)

tab_2627, tab_hist, tab_pot, tab_now = st.tabs(["2026-27 money so far", "Money earned (history)", "Potential by stage reached (history)", "Calculator: current format"])

with tab_hist:
    st.caption("Sources: 2003-04 → 2019-20 moneycoefficient.com via the Internet Archive (with a component breakdown); "
               "2020-21 → 2024-25 UEFA's yearly distribution reports, taken from your own footballdb pipeline's backup "
               "(25 Oct 2026). Those report totals match moneycoefficient to the euro for 2003-04 → 2018-19. For 2019-20 the "
               "archived page was short of UEFA's final figures, so the report total is used and the gap shown as 'Other'. "
               "From 2020-21 the table also includes clubs paid only for the qualifying rounds. Stages come from UEFA's match feed.")
    data_gap("2020-21 onwards has the total per club only (no split into starting fee, bonuses, coefficient or market pool). "
             "2025-26 is not in the backup yet.")
    c1, c2 = st.columns([2, 1])
    rng = c1.select_slider("Seasons", options=seasons, value=(seasons[0], seasons[-1]))
    spain = c2.toggle("Spanish clubs only", value=False)
    d = ucl[(ucl.season >= rng[0]) & (ucl.season <= rng[1])]
    if spain:
        d = d[d.is_spanish]
    agg = d.groupby("club")[list(COMP) + ["total"]].sum().sort_values("total", ascending=False)
    top_n = st.slider("Clubs to show", 5, 40, 15)
    top = agg.head(top_n).reset_index().melt(id_vars="club", value_vars=list(COMP), var_name="component", value_name="eur")
    top["component"] = top["component"].map(COMP)
    fig = px.bar(top, x="eur", y="club", color="component", orientation="h",
                 title=f"Total UCL prize money {rng[0]} → {rng[1]}", labels={"eur": "EUR", "club": ""})
    fig.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(fig, use_container_width=True)

    m1, m2, m3 = st.columns(3)
    m1.metric("Total distributed (selection)", eur_m(d.total.sum()))
    m2.metric("Top earner", agg.index[0], eur_m(agg.total.iloc[0]))
    m3.metric("Clubs", f"{d.club.nunique()}")

    per_season = d.groupby("season").total.sum().reset_index()
    st.plotly_chart(px.line(per_season, x="season", y="total", markers=True, title="Prize money paid to the clubs shown, per season",
                            labels={"total": "EUR"}), use_container_width=True)
    with st.expander("Club-season table"):
        show = d[["season", "club", "stage", "total"] + list(COMP) + ["source"]].sort_values(["season", "total"], ascending=[False, False])
        st.dataframe(show, hide_index=True, use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format="€%d") for c in ["total"] + list(COMP)})

with tab_pot:
    st.markdown("What clubs actually earned, grouped by **how far they went** (the notebook's 'Stage' logic).")
    season = st.select_slider("Season", options=seasons, value=seasons[-1], key="pot_season")
    s = ucl[ucl.season == season]
    g = s.groupby("stage").total.agg(["median", "min", "max", "count"]).reindex(STAGE_ORDER).reset_index()
    fig = px.bar(g, x="stage", y="median", error_y=g["max"] - g["median"], error_y_minus=g["median"] - g["min"],
                 title=f"{season}: median total earned by stage reached (bars show min-max)", labels={"median": "EUR", "stage": ""})
    st.plotly_chart(fig, use_container_width=True)
    cols = st.columns(len(STAGE_ORDER))
    for col, row in zip(cols, g.itertuples()):
        col.metric(row.stage, eur_m(row.median))
    trend = ucl.groupby(["season", "stage"]).total.median().reset_index()
    fig2 = px.line(trend, x="season", y="total", color="stage", category_orders={"stage": STAGE_ORDER[::-1]},
                   title="Median earnings by stage reached, over time", labels={"total": "EUR"})
    st.plotly_chart(fig2, use_container_width=True)

with tab_now:
    from soccer_story.ucl import add_value_pillar, season_money_if_table_ended
    from utils import PROCESSED, ROOT

    r = UCLRates()
    GENERIC = "No club / generic"
    stand_c = load("ucl_2026_27_standings.csv")
    vp_dir = ROOT / "data" / "raw" / "ucl_uefa_reports"
    vp_tbl = None
    if (vp_dir / "ucl_2026_27_value_pillar_footballdb.csv").exists():
        vp_tbl = add_value_pillar(season_money_if_table_ended(stand_c), vp_dir).set_index("team")
    clubs_c = stand_c.sort_values("rank").team.tolist()
    default_club = next((c for c in clubs_c if "betis" in c.lower()), GENERIC)

    c0, c5 = st.columns([2, 1])
    club = c0.selectbox("Club", [GENERIC] + clubs_c, index=([GENERIC] + clubs_c).index(default_club), key="calc_club")
    incl_vp = c5.toggle("Include value pillar", value=True, key="calc_vp",
                        help="Adds the chosen club's estimated value pillar (European + non-European parts).")
    picked = club != GENERIC
    row_c = stand_c[stand_c.team == club].iloc[0] if picked else None
    d_wins = int(row_c.won) if picked else 5
    d_draws = int(row_c.drawn) if picked else 1
    rank_col = "rank"
    d_pos = int(row_c[rank_col]) if picked else 6
    k = club.replace(" ", "_")

    c1, c2, c3, c4 = st.columns(4)
    wins = c1.number_input("League-phase wins", 0, 8, d_wins, key=f"calc_w_{k}")
    draws = c2.number_input("League-phase draws", 0, 8 - wins, min(d_draws, 8 - wins), key=f"calc_d_{k}")
    pos = c3.slider("League-phase position", 1, 36, d_pos, key=f"calc_p_{k}")
    allowed = ["League phase"] if pos > 24 else ([s for s in KO_STAGES if s != "Knockout play-off"] if pos <= 8 else KO_STAGES)
    stage = c4.selectbox("Furthest stage", allowed, index=len(allowed) - 1 if pos <= 8 else 0, key=f"calc_s_{k}")
    if picked:
        st.caption(f"Prefilled from {club}'s real results so far: {int(row_c.played)} played, {d_wins} won, "
                   f"{d_draws} drawn, currently {d_pos}th. Wins, draws, position and stage can be edited.")

    vp_eu = vp_ne = 0.0
    vp_known = False
    if picked and vp_tbl is not None and club in vp_tbl.index and pd.notna(vp_tbl.loc[club, "value_pillar_est"]):
        vp_eu = float(vp_tbl.loc[club, "value_europe_est"])
        vp_ne = float(vp_tbl.loc[club, "value_non_europe_est"])
        vp_known = True
    use_vp = incl_vp and vp_known
    if incl_vp and picked and not vp_known:
        data_gap(f"no value-pillar estimate for {club}; showing fixed payments only.")
    vp_total = vp_eu + vp_ne if use_vp else 0.0

    if use_vp:
        st.markdown("Fixed UEFA payments in the 36-club league format (2024-27 cycle, 2024-25 amounts), "
                    f"**plus {club}'s estimated value pillar** ({eur_m(vp_eu)} European part + {eur_m(vp_ne)} non-European part).")
    elif picked:
        st.markdown("Fixed UEFA payments in the 36-club league format (2024-27 cycle, 2024-25 amounts). "
                    "The **value pillar** is switched off" + ("." if not incl_vp else " or unavailable for this club."))
    else:
        st.markdown("Fixed UEFA payments in the 36-club league format (2024-27 cycle, 2024-25 amounts). "
                    "The **value pillar** (10-year coefficient ranking + TV market ranking) depends on the club: "
                    "pick a club above to add its estimated value pillar.")

    parts = estimate_current_format(wins, draws, pos, stage, r)
    fixed_total = parts.pop("Total (excl. value pillar)")
    if use_vp:
        parts["Value pillar: European part (est.)"] = vp_eu
        parts["Value pillar: non-European part (est.)"] = vp_ne
    total = fixed_total + vp_total
    m1, m2 = st.columns(2)
    m1.metric("Estimated prize money" + (" (incl. value pillar)" if use_vp else ""), eur_m(total))
    if use_vp:
        m2.metric("Of which value pillar (est.)", eur_m(vp_total), f"fixed payments {eur_m(fixed_total)}", delta_color="off")
    bd = pd.DataFrame({"part": list(parts), "eur": list(parts.values())})
    bd["kind"] = bd.part.map(lambda x: "Value pillar (est.)" if x.startswith("Value pillar") else "Fixed payments")
    st.plotly_chart(px.bar(bd, x="part", y="eur", color="kind", title="Breakdown",
                           color_discrete_map={"Fixed payments": "#1f77b4", "Value pillar (est.)": "#31a354"},
                           labels={"eur": "EUR", "part": "", "kind": ""}), use_container_width=True)

    if picked:
        sims_path = PROCESSED / "ucl_2026_27_prize_sims.csv.gz"
        if sims_path.exists():
            sims = pd.read_csv(sims_path)
            if club in sims.columns:
                sv = sims[club] + vp_total
                st.subheader(f"Simulated outcomes for {club}")
                fig_h = px.histogram(pd.DataFrame({"eur_m": sv / 1e6}), x="eur_m", nbins=40,
                                     title=f"{club}: prize money across {len(sv):,} simulations"
                                           + (" (incl. value pillar)" if use_vp else " (fixed payments only)"),
                                     labels={"eur_m": "EUR million"})
                fig_h.add_vline(x=total / 1e6, line_dash="dash", line_color="#c8102e",
                                annotation_text="calculator", annotation_position="top")
                st.plotly_chart(fig_h, use_container_width=True)
                q = sv.quantile([0.1, 0.5, 0.9])
                h1, h2, h3, h4 = st.columns(4)
                h1.metric("Average", eur_m(sv.mean()))
                h2.metric("10th percentile", eur_m(q.loc[0.1]))
                h3.metric("Median", eur_m(q.loc[0.5]))
                h4.metric("90th percentile", eur_m(q.loc[0.9]))
                st.caption("From the saved Monte Carlo simulations of the rest of the 2026-27 league phase and knockouts "
                           "(same as the UCL 2026-27 predictions page). They use the club's real results so far and its "
                           "simulated finishing position and knockout run, not the wins, draws, position and stage chosen "
                           "above. The value pillar is added as a constant when the toggle is on.")
        else:
            data_gap("saved prediction simulations not found; run scripts/build_data.py --only ucl_predictions.")

    st.subheader("Potential by league position")
    rows = []
    for p in range(1, 37):
        base = estimate_current_format(wins, draws, p, "League phase", r)["Total (excl. value pillar)"] + vp_total
        best = "Winner" if p <= 24 else "League phase"
        rows.append({"position": p, "guaranteed after league phase": base,
                     "if they go on to win it": estimate_current_format(wins, draws, p, best, r)["Total (excl. value pillar)"] + vp_total})
    pot = pd.DataFrame(rows).melt(id_vars="position", var_name="scenario", value_name="eur")
    st.plotly_chart(px.line(pot, x="position", y="eur", color="scenario", markers=True,
                            title=f"Prize money by league-phase position (with {wins} wins, {draws} draws"
                                  + (f", incl. {club}'s value pillar" if use_vp else "") + ")",
                            labels={"eur": "EUR", "position": "League-phase position"}), use_container_width=True)
    st.caption("Source: UEFA circular 13/2024. Starting fee €18.62m; €2.1m per win, €0.7m per draw; ranking shares of €275k "
               "(36 for 1st … 1 for 36th); €2m for positions 1-8 and €1m for 9-16; play-off €1m, round of 16 €11m, "
               "quarter-finals €12.5m, semi-finals €15m, final €18.5m, winner +€6.5m. "
               + ("Value pillar estimates: UEFA circular 32/2025 share values and this season's value-pillar rankings "
                  "from your footballdb pipeline (backup of 25 Oct 2026)." if picked else ""))

with tab_2627:
    from soccer_story.ucl import add_value_pillar, season_money_if_table_ended
    from utils import ROOT
    st.subheader("2026-27: earned so far, and what each club gets if the league phase ended today")
    stand = load("ucl_2026_27_standings.csv")
    um = load("ucl_2026_27_matches.csv")
    fin = um[um.status == "FINISHED"]
    last = pd.to_datetime(fin.kickoff_utc.max()).tz_convert("Europe/Madrid")
    money = season_money_if_table_ended(stand)
    vp_dir = ROOT / "data" / "raw" / "ucl_uefa_reports"
    if (vp_dir / "ucl_2026_27_value_pillar_footballdb.csv").exists():
        money = add_value_pillar(money, vp_dir)
    else:
        for c in ["value_europe_est", "value_non_europe_est", "value_pillar_est"]:
            money[c] = float("nan")
        money["earned_so_far_incl_value"] = money.earned_so_far
        money["total_if_ended_now_incl_value"] = money.total_if_ended_now
        money["total_if_reach_r16_incl_value"] = money.total_if_reach_r16
    money["position_bonus"] = money.top16_bonus + money.playoff_fee + np.where(money.position <= 8, 11.0e6, 0.0)

    st.caption(f"Real results from UEFA's public match feed: {len(fin)} of {len(um)} league-phase games "
               f"(matchdays 1-{fin.matchday.max()}), last result {last:%d %b %Y}. Fixed amounts are UEFA's 2024-27 "
               "payments. **Earned so far** = €18.62m participation fee + €2.1m per win + €0.7m per draw. "
               "**If the league phase ended today** adds the ranking money for the current position ((37 − position) × €275k), "
               "the top-16 bonus (€2m for 1-8, €1m for 9-16), the €1m knockout play-off fee (9-24) and the €11m "
               "round-of-16 fee (1-8 directly, 9-24 if they win the play-off). Clubs 25-36 are eliminated.")
    st.caption("**Value pillar (estimate):** UEFA's 2024-27 replacement for the old market pool. It has two parts: the "
               "**European part** (country TV-market ranking combined with the 5-year coefficient ranking) and the "
               "**non-European part** (10-year coefficient ranking). Amounts use UEFA circular 32/2025 share values "
               "(€935k and €346k per share) and this season's value-pillar rankings as computed by your footballdb "
               "pipeline (backup of 25 Oct 2026). It does not depend on results, so it is the same in both views. "
               "UEFA pays 75% of it in November and 25% in June; the final amount can change with any surplus.")

    clubs = money.team.tolist()
    default = next((c for c in clubs if "betis" in c.lower()), clubs[0])
    csel, ctog = st.columns([2, 2])
    pick = csel.selectbox("Club", clubs, index=clubs.index(default), key="money_2627_club")
    SO_FAR, ENDED = "Earned so far", "If the league phase ended today"
    state = ctog.radio("Show", [SO_FAR, ENDED], horizontal=True, key="money_2627_state")
    ended = state == ENDED
    row = money[money.team == pick].iloc[0]
    vp = row.value_pillar_est

    fixed_now = row.total_if_ended_now if ended else row.earned_so_far
    total_now = row.total_if_ended_now_incl_value if ended else row.earned_so_far_incl_value
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"{pick}: {state.lower()}, fixed payments", eur_m(fixed_now),
              f"{int(row.position)}th now, {int(row.won)} win{'' if row.won == 1 else 's'}, "
              f"{int(row.drawn)} draw{'' if row.drawn == 1 else 's'}", delta_color="off")
    c2.metric("Value pillar (est.)", eur_m(vp),
              f"Europe {eur_m(row.value_europe_est)} + non-Europe {eur_m(row.value_non_europe_est)}", delta_color="off")
    c3.metric(f"{state}, incl. value pillar", eur_m(total_now))
    if ended and 9 <= row.position <= 24:
        c4.metric("If they also reach the last 16", eur_m(row.total_if_reach_r16_incl_value))
    else:
        other = row.earned_so_far_incl_value if ended else row.total_if_ended_now_incl_value
        c4.metric("Earned so far, incl. value pillar" if ended else "If ended today, incl. value pillar", eur_m(other))

    if ended:
        where = ("go straight to the round of 16" if row.position <= 8 else
                 "go to the knockout play-off" if row.position <= 24 else "are eliminated")
        extra = (f" If they also win the play-off and reach the last 16: **{eur_m(row.total_if_reach_r16_incl_value)}**."
                 if 9 <= row.position <= 24 else "")
        st.info(f"**{pick}** have earned **{eur_m(row.earned_so_far_incl_value)}** so far including the estimated value "
                f"pillar ({eur_m(row.earned_so_far)} fixed payments). If the league phase ended today, they are "
                f"{int(row.position)}th and {where}, taking them to **{eur_m(row.total_if_ended_now_incl_value)}** "
                f"({eur_m(row.total_if_ended_now)} fixed + {eur_m(vp)} value pillar, est.).{extra}")
    else:
        st.info(f"**{pick}** have earned **{eur_m(row.earned_so_far)}** in fixed payments so far, plus an estimated "
                f"**{eur_m(vp)}** from the value pillar: **{eur_m(row.earned_so_far_incl_value)}** in total. "
                f"If the league phase ended today: **{eur_m(row.total_if_ended_now_incl_value)}**.")

    if ended:
        parts = [("participation_fee", "Participation fee"), ("match_bonuses", "Win/draw bonuses"),
                 ("ranking_money", "Ranking money"), ("position_bonus", "Top-16 bonus + play-off / R16 fee"),
                 ("value_europe_est", "Value pillar: European part (est.)"),
                 ("value_non_europe_est", "Value pillar: non-European part (est.)")]
        tot_col = "total_if_ended_now_incl_value"
    else:
        parts = [("participation_fee", "Participation fee"), ("match_bonuses", "Win/draw bonuses"),
                 ("value_europe_est", "Value pillar: European part (est.)"),
                 ("value_non_europe_est", "Value pillar: non-European part (est.)")]
        tot_col = "earned_so_far_incl_value"
    chart = money.sort_values(tot_col, ascending=True)
    fig = go.Figure()
    palette = {"Participation fee": "#9ecae1", "Win/draw bonuses": "#3182bd", "Ranking money": "#fdae6b",
               "Top-16 bonus + play-off / R16 fee": "#e6550d", "Value pillar: European part (est.)": "#a1d99b",
               "Value pillar: non-European part (est.)": "#31a354"}
    for col, name in parts:
        fig.add_bar(y=chart.team, x=chart[col].fillna(0) / 1e6, name=name, orientation="h",
                    marker_color=palette[name], hovertemplate="%{y}: €%{x:.2f}m<extra>" + name + "</extra>")
    fig.add_scatter(y=chart.team, x=chart[tot_col] / 1e6, mode="text",
                    text=chart[tot_col].map(lambda v: f"€{v / 1e6:.1f}m"),
                    textposition="middle right", showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack", height=1000, title=f"{state}: all 36 clubs (selected club in red)",
                      xaxis_title="EUR million", yaxis_title="", legend=dict(orientation="h", y=-0.06),
                      margin=dict(r=80))
    fig.update_xaxes(range=[0, chart[tot_col].max() / 1e6 * 1.12])
    fig.update_yaxes(tickfont=dict(size=12),
                     ticktext=[f"<b style='color:#c8102e'>{t}</b>" if t == pick else t for t in chart.team],
                     tickvals=chart.team)
    st.plotly_chart(fig, use_container_width=True)
    if money.value_pillar_est.isna().any():
        data_gap("no value-pillar ranking for: " + ", ".join(money[money.value_pillar_est.isna()].team)
                 + ". Their value pillar is unknown.")

    st.markdown(f"**All 36 clubs: {state.lower()}** (click a column header to sort)")
    if ended:
        cols = ["position", "team", "points", "participation_fee", "match_bonuses", "ranking_money", "top16_bonus",
                "status_if_ended_now", "playoff_fee", "total_if_ended_now", "value_europe_est", "value_non_europe_est",
                "value_pillar_est", "total_if_ended_now_incl_value", "total_if_reach_r16_incl_value"]
    else:
        cols = ["position", "team", "played", "won", "drawn", "points", "participation_fee", "match_bonuses",
                "earned_so_far", "value_europe_est", "value_non_europe_est", "value_pillar_est", "earned_so_far_incl_value"]
    labels = {"position": "Pos", "team": "Club", "played": "P", "won": "W", "drawn": "D", "points": "Pts",
              "participation_fee": "Participation fee", "match_bonuses": "Win/draw bonuses",
              "earned_so_far": "Earned so far (fixed)", "ranking_money": "Ranking money", "top16_bonus": "Top-16 bonus",
              "status_if_ended_now": "If league phase ended now", "playoff_fee": "Play-off fee",
              "total_if_ended_now": "Total if ended now (fixed)", "value_europe_est": "Value pillar: Europe (est.)",
              "value_non_europe_est": "Value pillar: non-Europe (est.)", "value_pillar_est": "Value pillar total (est.)",
              "earned_so_far_incl_value": "Earned so far incl. value pillar (est.)",
              "total_if_ended_now_incl_value": "If ended now incl. value pillar (est.)",
              "total_if_reach_r16_incl_value": "If reach last 16 incl. value pillar (est.)"}
    eur_cols = [c for c in cols if c.endswith(("fee", "bonuses", "so_far", "money", "bonus", "now", "est", "value"))]
    show = money.sort_values(tot_col, ascending=False)[cols].rename(columns=labels)
    st.dataframe(show, hide_index=True, use_container_width=True, height=36 * 37,
                 column_config={labels[c]: st.column_config.NumberColumn(format="€%.0f") for c in eur_cols})
    st.caption("'Total if ended now' counts the round-of-16 fee only for clubs 1-8. 'If reach last 16' adds it for "
               "clubs 9-24; it is empty for clubs 25-36, who cannot reach the last 16. Value-pillar columns are estimates.")
