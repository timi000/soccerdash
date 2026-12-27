"""Transfer spending impact on league points won and league titles."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from utils import calendar_season_note, load, page_header, table_height, sort_leagues

from soccer_story import transfer_impact as ti

page_header(
    "💰 Transfer spending impact",
    "How strongly does transfer spending (1-year gross, net, and 3-year rolling) drive league points and league titles?",
)

transfers = load("transfer_totals.csv")
tables = load("league_tables.csv")


@st.cache_data
def _cached_joined(completed_only: bool):
    return ti.join_transfers_and_tables(transfers, tables, completed_only=completed_only)


c1, c2, c3, c4 = st.columns([1.4, 1.3, 1.3, 1.0])
include_in_progress = c4.checkbox("Include 2026-27", value=False, key="ti_in_prog")
joined_all, match_stats = _cached_joined(completed_only=not include_in_progress)

all_leagues = sort_leagues(joined_all["league"].unique().tolist())
sel_leagues = c1.multiselect("Leagues", all_leagues, default=all_leagues, key="ti_leagues")

min_yr, max_yr = int(joined_all["season_year"].min()), int(joined_all["season_year"].max())
yr_range = c2.slider("Season start year", min_yr, max_yr, (max(min_yr, 2005), max_yr), key="ti_years")

METRIC_OPTIONS = {
    "1-year gross spend (€m)": ("spend_m", "spend_rank"),
    "1-year net spend (€m)": ("net_spend_m", "net_spend_rank"),
    "3-year rolling gross spend (€m)": ("rolling_3y_spend_m", "rolling_3y_spend_rank"),
    "3-year rolling net spend (€m)": ("rolling_3y_net_m", "net_spend_rank"),
}
metric_label = c3.selectbox("Spending metric", list(METRIC_OPTIONS.keys()), index=0, key="ti_metric")
x_col, rank_col = METRIC_OPTIONS[metric_label]

df = joined_all[
    joined_all["league"].isin(sel_leagues)
    & (joined_all["season_year"] >= yr_range[0])
    & (joined_all["season_year"] <= yr_range[1])
].copy()

if df.empty:
    st.warning("No club-seasons match the selected filters.")
    st.stop()

st.caption(
    f"Matched **{match_stats['matched_rows']:,} / {match_stats['total_transfer_rows']:,}** "
    f"({match_stats['matched_rows'] / max(1, match_stats['total_transfer_rows']) * 100:.1f}%) "
    f"transfer club-seasons cleanly to league_tables.csv. Showing **{len(df):,}** club-seasons in current filter."
)
calendar_season_note(sel_leagues)

reg = ti.regression_summary(df, x_col, "pts")
reg_1y = ti.regression_summary(df, "spend_m", "pts")
reg_net = ti.regression_summary(df, "net_spend_m", "pts")
reg_3y = ti.regression_summary(df, "rolling_3y_spend_m", "pts")

k1, k2, k3, k4 = st.columns(4)
k1.metric("Pearson r", f"{reg['pearson_r']:.3f}", f"R² = {reg['r2'] * 100:.1f}% variance explained")
k2.metric("Spearman ρ (rank)", f"{reg['spearman_rho']:.3f}", "Rank-order correlation")
k3.metric("Slope (pts per €50m)", f"{reg['slope'] * 50:+.2f} pts", f"{reg['slope'] * 10:+.2f} pts per €10m")
champ_df = df[df["is_champion"]]
k4.metric(
    "Champions in Top-3 spend",
    f"{int((champ_df[rank_col] <= 3).sum())} / {len(champ_df)}",
    f"{(champ_df[rank_col] <= 3).mean() * 100:.1f}% of titles" if len(champ_df) else "–",
)

tab_scatter, tab_titles, tab_horizon, tab_over = st.tabs([
    "📈 Spend vs Points",
    "🏆 Impact on League Wins",
    "⏱️ 1-Year vs 3-Year Spend",
    "⚡ Over- & Underperformers",
])

with tab_scatter:
    fig = px.scatter(
        df,
        x=x_col,
        y="pts",
        color="league",
        category_orders={"league": all_leagues},
        symbol="is_champion",
        symbol_map={True: "star", False: "circle"},
        hover_data=["team", "season", "position", "spend_m", "net_spend_m", "rolling_3y_spend_m"],
        opacity=0.65,
        labels={x_col: metric_label, "pts": "League points", "league": "League", "is_champion": "Champion"},
    )
    if not np.isnan(reg["slope"]):
        xs = np.linspace(float(df[x_col].min()), float(df[x_col].max()), 80)
        ys = reg["intercept"] + reg["slope"] * xs
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", name=f"OLS trend (R²={reg['r2']:.2f})",
            line=dict(color="#1f2933", width=2.5, dash="dash"),
        ))
    fig.update_layout(height=460, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

with tab_titles:
    st.subheader("Title probability by within-league spending rank")
    buckets = ti.title_rate_by_spend_bucket(df, rank_col=rank_col)
    col_a, col_b = st.columns([1.2, 1.0])
    with col_a:
        fig_b = px.bar(
            buckets,
            x="bucket",
            y="win_rate_pct",
            text="win_rate_pct",
            color="win_rate_pct",
            color_continuous_scale="Reds",
            labels={"bucket": "Within-league spend rank", "win_rate_pct": "Title win rate (%)"},
        )
        fig_b.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_b.update_layout(height=350, margin=dict(l=10, r=10, t=20, b=10), coloraxis_showscale=False)
        st.plotly_chart(fig_b, use_container_width=True)
    with col_b:
        st.dataframe(
            buckets.rename(columns={
                "bucket": "Spending tier",
                "club_seasons": "Club-seasons",
                "titles": "Titles won",
                "win_rate_pct": "Win rate (%)",
                "share_of_titles_pct": "Share of all titles (%)",
            }),
            hide_index=True,
            use_container_width=True,
            height=table_height(len(buckets)),
        )
        if not champ_df.empty:
            non_champ = df[~df["is_champion"]]
            comp_tbl = pd.DataFrame([
                {
                    "Group": "League champions",
                    "Count": len(champ_df),
                    "Avg 1Y Gross (€m)": round(float(champ_df["spend_m"].mean()), 1),
                    "Avg 1Y Net (€m)": round(float(champ_df["net_spend_m"].mean()), 1),
                    "Avg 3Y Gross (€m)": round(float(champ_df["rolling_3y_spend_m"].mean()), 1),
                    "Median spend rank": round(float(champ_df["spend_rank"].median()), 1),
                },
                {
                    "Group": "Non-champions",
                    "Count": len(non_champ),
                    "Avg 1Y Gross (€m)": round(float(non_champ["spend_m"].mean()), 1),
                    "Avg 1Y Net (€m)": round(float(non_champ["net_spend_m"].mean()), 1),
                    "Avg 3Y Gross (€m)": round(float(non_champ["rolling_3y_spend_m"].mean()), 1),
                    "Median spend rank": round(float(non_champ["spend_rank"].median()), 1),
                },
            ])
            st.dataframe(comp_tbl, hide_index=True, use_container_width=True, height=table_height(len(comp_tbl)))

with tab_horizon:
    st.subheader("Single-season vs 3-year rolling spend")
    st.caption("Squads are built across multiple transfer windows, so 3-year rolling spend usually explains more points variance than a single window.")
    horizon_df = pd.DataFrame([
        {
            "Metric": "1-year gross spend",
            "Pearson r": round(reg_1y["pearson_r"], 3),
            "Spearman ρ": round(reg_1y["spearman_rho"], 3),
            "R² (%)": round(reg_1y["r2"] * 100, 1),
            "Pts per €50m": round(reg_1y["slope"] * 50, 2),
        },
        {
            "Metric": "1-year net spend",
            "Pearson r": round(reg_net["pearson_r"], 3),
            "Spearman ρ": round(reg_net["spearman_rho"], 3),
            "R² (%)": round(reg_net["r2"] * 100, 1),
            "Pts per €50m": round(reg_net["slope"] * 50, 2),
        },
        {
            "Metric": "3-year rolling gross spend",
            "Pearson r": round(reg_3y["pearson_r"], 3),
            "Spearman ρ": round(reg_3y["spearman_rho"], 3),
            "R² (%)": round(reg_3y["r2"] * 100, 1),
            "Pts per €50m": round(reg_3y["slope"] * 50, 2),
        },
    ])
    st.dataframe(horizon_df, hide_index=True, use_container_width=True, height=table_height(len(horizon_df)))

    # League-by-league R² comparison
    lg_rows = []
    for lg in sort_leagues(df["league"].unique()):
        g = df[df["league"] == lg]
        r1 = ti.regression_summary(g, "spend_m", "pts")
        r3 = ti.regression_summary(g, "rolling_3y_spend_m", "pts")
        lg_rows.append({
            "League": lg,
            "1Y Gross r": round(r1["pearson_r"], 3),
            "1Y Gross R² (%)": round(r1["r2"] * 100, 1),
            "3Y Rolling r": round(r3["pearson_r"], 3),
            "3Y Rolling R² (%)": round(r3["r2"] * 100, 1),
        })
    st.dataframe(pd.DataFrame(lg_rows), hide_index=True, use_container_width=True, height=table_height(len(lg_rows)))

with tab_over:
    st.subheader(f"Biggest overperformers & underperformers (vs {metric_label})")
    with_exp = ti.add_expected_points(df, x_col=x_col, y_col="pts")
    cols_show = ["league", "season", "team", "position", x_col, "pts", "expected_pts", "pts_over_expected"]
    ren = {
        "league": "League",
        "season": "Season",
        "team": "Club",
        "position": "Pos",
        x_col: metric_label,
        "pts": "Actual Pts",
        "expected_pts": "Expected Pts",
        "pts_over_expected": "Over/Under",
    }
    o1, o2 = st.columns(2)
    with o1:
        st.markdown("**Top 15 overperformers**")
        over = with_exp.sort_values("pts_over_expected", ascending=False).head(15)[cols_show].rename(columns=ren)
        over[metric_label] = over[metric_label].round(1)
        st.dataframe(over, hide_index=True, use_container_width=True, height=table_height(len(over)))
    with o2:
        st.markdown("**Top 15 underperformers**")
        under = with_exp.sort_values("pts_over_expected", ascending=True).head(15)[cols_show].rename(columns=ren)
        under[metric_label] = under[metric_label].round(1)
        st.dataframe(under, hide_index=True, use_container_width=True, height=table_height(len(under)))
