"""Fine-tuned 12-factor Entertainment Index across all covered leagues."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from utils import calendar_season_note, get_qp, load, page_header, set_qp, sort_leagues, table_height

from soccer_story import entertainment as ent

page_header(
    "🎢 Entertainment Index",
    "Fine-tune a 12-factor composite score measuring goals, drama, closeness, upsets, and run-in volatility across seasons and leagues.",
)

matches = load("matches.csv")
tables = load("league_tables.csv")
pbm = load("points_by_matchday.csv")

WINDOW_OPTIONS = {
    "Last 12 matchdays (default)": 12,
    "Last 10 matchdays": 10,
    "Last 15 matchdays": 15,
    "Full season (MD 5+)": None,
}


@st.cache_data
def _cached_raw(last_n: int | None, completed_only: bool) -> pd.DataFrame:
    return ent.compute_raw_factors(
        matches, tables, pbm, last_n_matchdays=last_n, completed_only=completed_only
    )


# Top scope controls
c1, c2, c3 = st.columns([1.4, 1.8, 1.0])
window_label = c1.selectbox(
    "Run-in window (factors 2–8)",
    list(WINDOW_OPTIONS.keys()),
    index=0,
    key="ent_window",
    help="Matchday-averaged factors (position changes and all 6 point-gap metrics) are averaged over ONLY this run-in window.",
)
last_n = WINDOW_OPTIONS[window_label]

all_leagues = sort_leagues(matches["league"].dropna().unique().tolist())
qp_leagues_raw = get_qp("leagues")
if qp_leagues_raw:
    qp_leagues = [lg.strip() for lg in qp_leagues_raw.split(",") if lg.strip() in all_leagues]
    default_leagues = qp_leagues or all_leagues
else:
    default_leagues = all_leagues

sel_leagues = c2.multiselect("Leagues", all_leagues, default=default_leagues, key="ent_leagues")

include_in_progress = c3.checkbox(
    "Include 2026-27 (in progress)",
    value=False,
    key="ent_in_progress",
)

raw_all = _cached_raw(last_n, completed_only=not include_in_progress)
pool = raw_all[raw_all["league"].isin(sel_leagues)].copy() if sel_leagues else raw_all.copy()

avail_seasons = sorted(pool["season"].dropna().unique().tolist())
season_start = avail_seasons[0] if avail_seasons else None
season_end = avail_seasons[-1] if avail_seasons else None
if len(avail_seasons) > 1:
    default_start = "1995-96" if "1995-96" in avail_seasons else avail_seasons[0]
    default_end = avail_seasons[-1]
    qp_start = get_qp("start")
    qp_end = get_qp("end")
    if qp_start in avail_seasons:
        default_start = qp_start
    if qp_end in avail_seasons:
        default_end = qp_end
    if default_start > default_end:
        default_start, default_end = default_end, default_start
    slider_key = f"ent_season_range_{int(include_in_progress)}"
    if slider_key in st.session_state:
        cur_s, cur_e = st.session_state[slider_key]
        if cur_s not in avail_seasons or cur_e not in avail_seasons:
            del st.session_state[slider_key]
    season_start, season_end = st.select_slider(
        "Season pool",
        options=avail_seasons,
        value=(default_start, default_end),
        key=slider_key,
    )
    pool = pool[(pool["season"] >= season_start) & (pool["season"] <= season_end)].copy()

set_qp(
    leagues=",".join(sel_leagues) if sel_leagues else None,
    start=season_start,
    end=season_end,
)

if pool.empty:
    st.warning("No league-seasons match the selected filters.")
    st.stop()
calendar_season_note(sel_leagues or all_leagues)

# Fine-tuning controls
if "ent_reset_counter" not in st.session_state:
    st.session_state["ent_reset_counter"] = 0

with st.expander("🎛️ Fine-tune factor weights & directions (12 factors)", expanded=False):
    st.caption(
        "Defaults: **Higher = more entertaining** for Goals/Game, Avg position change, Mid-table strength, and Bottom teams strength. "
        "**Lower = more entertaining** for all 6 point-gap metrics, Big win index (3+ goals), and Blowout index (5+ goals). "
        "18-team leagues automatically use 17th–15th (relegation race), 16th–11th (relegation tightness), 7–11 vs top 5 (mid-table), and 12–16 vs top 5 (bottom)."
    )
    rc = st.session_state["ent_reset_counter"]
    if st.button("Reset to defaults", key=f"ent_reset_btn_{rc}"):
        st.session_state["ent_reset_counter"] = rc + 1
        st.rerun()

    weights: dict[str, float] = {}
    directions: dict[str, bool] = dict(ent.DEFAULT_DIRECTIONS)
    cols = st.columns(3)
    for idx, f in enumerate(ent.FACTORS):
        col = cols[idx % 3]
        dir_txt = "↑ higher" if f.higher_is_better else "↓ lower"
        weights[f.key] = col.slider(
            f"{idx + 1}. {f.label} ({dir_txt})",
            min_value=0.0,
            max_value=5.0,
            value=1.0,
            step=0.25,
            key=f"ent_w_{f.key}_{rc}",
            help=f.description,
        )

    d1, d2 = st.columns(2)
    big_win_lower = d1.checkbox(
        "Big win index (3+): fewer big wins = more entertaining",
        value=True,
        key=f"ent_dir_bw_{rc}",
    )
    blowout_lower = d2.checkbox(
        "Blowout index (5+): fewer blowouts = more entertaining",
        value=True,
        key=f"ent_dir_bo_{rc}",
    )
    directions["big_win_rate"] = not big_win_lower
    directions["blowout_rate"] = not blowout_lower

scored = ent.score_entertainment(pool, weights=weights, directions=directions)

# KPI summary
top = scored.iloc[0]
bot = scored.iloc[-1]
lg_avg = scored.groupby("league")["entertainment_index"].mean().sort_values(ascending=False)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Most entertaining season", f"{top['league']} {top['season']}", f"Score: {top['entertainment_index']:.1f} / 100")
k2.metric("Least entertaining season", f"{bot['league']} {bot['season']}", f"Score: {bot['entertainment_index']:.1f} / 100")
k3.metric("Top league average", lg_avg.index[0], f"{lg_avg.iloc[0]:.1f} avg across {len(scored[scored.league == lg_avg.index[0]])} seasons")
k4.metric("Seasons scored", f"{len(scored)}", f"Window: {window_label}")

tab_rank, tab_cmp, tab_leagues, tab_detail = st.tabs([
    "🏆 Season rankings",
    "⚖️ Compare seasons directly",
    "📈 Leagues & trends",
    "🔍 Factor breakdown",
])

with tab_rank:
    st.caption(
        f"Every factor is normalized to 0–100 across the {len(scored)} selected league-seasons "
        f"(run-in factors 2–8 averaged over **{window_label}**)."
    )
    rank_cols = ["rank", "league", "season", "entertainment_index"] + [f.key for f in ent.FACTORS]
    rename_map = {
        "rank": "#",
        "league": "League",
        "season": "Season",
        "entertainment_index": "Index",
        "goals_per_game": "GPG",
        "avg_position_change": "Pos Chg %",
        "title_race_gap": "1st–2nd",
        "top5_gap": "1st–5th",
        "ucl_race_gap": "4th–6th",
        "euro_drama_gap": "4th–10th",
        "relegation_race_gap": "Rel Race",
        "relegation_tightness_gap": "Rel Tight",
        "big_win_rate": "Big Win %",
        "blowout_rate": "Blowout %",
        "mid_table_strength": "Mid vs T5",
        "bottom_strength": "Bot vs T5",
    }
    shown = scored[rank_cols].rename(columns=rename_map)
    for c in shown.columns[3:]:
        shown[c] = shown[c].round(2)
    st.dataframe(shown, hide_index=True, use_container_width=True, height=table_height(len(shown), max_rows=25))
    st.download_button(
        "Download rankings (CSV)",
        shown.to_csv(index=False).encode(),
        "entertainment_index_rankings.csv",
        "text/csv",
    )

with tab_cmp:
    st.subheader("Compare specific seasons side-by-side")
    st.caption("Pick 2 to 6 individual league-seasons (from the same league or different leagues) to compare across all 12 factors.")
    all_keys = scored.sort_values(["season", "league"], ascending=[False, True])["season_key"].tolist()
    default_picks = scored.head(3)["season_key"].tolist()
    chosen_keys = st.multiselect(
        "Select league-seasons to compare",
        options=all_keys,
        default=default_picks,
        max_selections=6,
        key="ent_cmp_seasons",
    )
    if len(chosen_keys) < 2:
        st.info("Select at least two league-seasons above to compare them side-by-side.")
    else:
        cmp_df = scored[scored["season_key"].isin(chosen_keys)].copy()
        # Radar chart of 0-100 factor scores
        fig_radar = go.Figure()
        labels = [f.label for f in ent.FACTORS]
        for _, row in cmp_df.iterrows():
            vals = [float(row[f"score_{f.key}"]) for f in ent.FACTORS]
            fig_radar.add_trace(go.Scatterpolar(
                r=vals + [vals[0]],
                theta=labels + [labels[0]],
                fill="toself",
                name=f"{row['season_key']} ({row['entertainment_index']:.1f})",
                opacity=0.65,
            ))
        fig_radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            height=480,
            margin=dict(l=40, r=40, t=30, b=30),
        )
        st.plotly_chart(fig_radar, use_container_width=True)

        # Side-by-side raw values + 0-100 scores table
        rows_cmp = []
        for f in ent.FACTORS:
            entry = {"Factor": f.label, "Unit": f.unit, "Direction": "Higher better" if directions[f.key] else "Lower better"}
            for _, r in cmp_df.iterrows():
                entry[f"{r['season_key']} (raw)"] = round(float(r[f.key]), 2)
                entry[f"{r['season_key']} (0–100)"] = round(float(r[f"score_{f.key}"]), 1)
            rows_cmp.append(entry)
        # Composite row at top
        comp_row = {"Factor": "OVERALL ENTERTAINMENT INDEX", "Unit": "0–100", "Direction": "Higher better"}
        for _, r in cmp_df.iterrows():
            comp_row[f"{r['season_key']} (raw)"] = round(float(r["entertainment_index"]), 2)
            comp_row[f"{r['season_key']} (0–100)"] = int(r["rank"])
        cmp_df = pd.DataFrame([comp_row] + rows_cmp)
        st.dataframe(cmp_df, hide_index=True, use_container_width=True, height=table_height(len(cmp_df)))

with tab_leagues:
    st.subheader("League averages & trends over time")
    lg_summary = scored.groupby("league", as_index=False).agg(
        seasons=("season", "size"),
        avg_index=("entertainment_index", "mean"),
        best_index=("entertainment_index", "max"),
        avg_gpg=("goals_per_game", "mean"),
        avg_title_gap=("title_race_gap", "mean"),
        avg_pos_chg=("avg_position_change", "mean"),
    ).sort_values("avg_index", ascending=False)
    for c in ("avg_index", "best_index", "avg_gpg", "avg_title_gap", "avg_pos_chg"):
        lg_summary[c] = lg_summary[c].round(2)

    st.dataframe(
        lg_summary.rename(columns={
            "league": "League",
            "seasons": "Seasons",
            "avg_index": "Avg Index",
            "best_index": "Peak Index",
            "avg_gpg": "Avg GPG",
            "avg_title_gap": "Avg 1st–2nd Gap",
            "avg_pos_chg": "Avg Pos Chg %",
        }),
        hide_index=True,
        use_container_width=True,
        height=table_height(len(lg_summary)),
    )

    trend_df = scored.sort_values("season")
    fig_trend = px.line(
        trend_df,
        x="season",
        y="entertainment_index",
        color="league",
        category_orders={"league": all_leagues},
        markers=True,
        labels={"season": "Season", "entertainment_index": "Entertainment Index", "league": "League"},
    )
    fig_trend.update_layout(height=400, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig_trend, use_container_width=True)

with tab_detail:
    st.subheader("Single-season factor breakdown")
    pick = st.selectbox(
        "Choose a league-season",
        options=scored["season_key"].tolist(),
        index=0,
        key="ent_detail_pick",
    )
    row = scored[scored["season_key"] == pick].iloc[0]
    st.caption(
        f"**{pick}** — Rank **#{int(row['rank'])}** of {len(scored)} · "
        f"Composite score **{row['entertainment_index']:.2f} / 100** · "
        f"{int(row['n_teams'])} teams · {int(row['matches'])} matches."
    )
    detail_rows = []
    for f in ent.FACTORS:
        detail_rows.append({
            "Factor": f.label,
            "Raw value": round(float(row[f.key]), 2),
            "Unit": f.unit,
            "0–100 Score": round(float(row[f"score_{f.key}"]), 1),
            "Weight": weights[f.key],
            "Direction": "Higher better" if directions[f.key] else "Lower better",
        })
    det_df = pd.DataFrame(detail_rows)
    fig_bar = px.bar(
        det_df.sort_values("0–100 Score"),
        x="0–100 Score",
        y="Factor",
        orientation="h",
        range_x=[0, 100],
        color="0–100 Score",
        color_continuous_scale="RdYlGn",
    )
    fig_bar.update_layout(height=400, margin=dict(l=10, r=10, t=10, b=10), coloraxis_showscale=False)
    st.plotly_chart(fig_bar, use_container_width=True)
    st.dataframe(det_df, hide_index=True, use_container_width=True, height=table_height(len(det_df)))
