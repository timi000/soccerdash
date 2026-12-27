"""Most Improved page: Same-Matchday YoY (incl. 2026-27) and Full Season-over-Season."""
import pandas as pd
import plotly.express as px
import streamlit as st
from utils import PROCESSED, add_crest_and_link_columns, calendar_season_note, data_gap, load, load_json, page_header, sort_leagues, table_height

from soccer_story import matchday_tables as mdt
from soccer_story import most_improved as mi

page_header(
    "🚀 Most improved",
    "Track the biggest year-over-year points, PPG, goal-difference, and table-position turnarounds.",
)

matches = load("matches.csv")
tables = load("league_tables.csv")
crests = load_json("club_crests.json")

official_fx = load("fixtures_2026_27.csv") if (PROCESSED / "fixtures_2026_27.csv").exists() else None
OFFICIAL_NOTE = (
    "2026-27 uses official calendar matchday numbers (fixtures_2026_27.csv), so brought-forward games "
    "such as La Liga's two MD 23 matches played on Dec 2 count only from Matchday 23 on."
)
league_list = sort_leagues(matches["league"].dropna().unique().tolist())
league_options = league_list + ["All leagues"]

league = st.selectbox("League", league_options, index=0, key="mi_league")
lg_arg = None if league == "All leagues" else league
calendar_season_note(league_list if lg_arg is None else lg_arg)

tab_md, tab_full = st.tabs(["Same matchday YoY (incl. 2026-27)", "Full season-over-season"])


def _render_comparison(compared: pd.DataFrame, new_clubs: pd.DataFrame, cur_label: str, prev_label: str, show_league_col: bool, csv_name: str) -> None:
    if compared.empty:
        data_gap(f"No clubs found in both {cur_label} and {prev_label}.")
        return

    best = compared.iloc[0]
    worst = compared.iloc[-1]
    best_climb = compared.sort_values(["delta_pos", "delta_pts"], ascending=[False, False]).iloc[0]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Biggest improver (pts)",
        best["team"],
        f"{int(best['delta_pts']):+d} pts ({int(best['pts_prev'])} → {int(best['pts'])})",
    )
    k2.metric(
        "Biggest climber (pos)",
        best_climb["team"],
        f"{int(best_climb['delta_pos']):+d} places (#{int(best_climb['pos_prev'])} → #{int(best_climb['position'])})",
    )
    k3.metric(
        "Biggest drop (pts)",
        worst["team"],
        f"{int(worst['delta_pts']):+d} pts ({int(worst['pts_prev'])} → {int(worst['pts'])})",
    )
    k4.metric(
        "Clubs compared",
        f"{len(compared)}",
        f"{len(new_clubs)} newly promoted / not in {prev_label}",
    )

    chart_df = compared.copy()
    chart_df["Label"] = (
        chart_df["team"] + " (" + chart_df["league"] + ")" if show_league_col else chart_df["team"]
    )
    chart_df["Direction"] = chart_df["delta_pts"].map(lambda x: "Improved" if x >= 0 else "Declined")
    if len(chart_df) > 25:
        plot_df = pd.concat([chart_df.head(12), chart_df.tail(12)], ignore_index=True)
        chart_title = f"Top 12 improvers & 12 biggest droppers: Δ Points ({cur_label} vs {prev_label})"
    else:
        plot_df = chart_df
        chart_title = f"Δ Points ({cur_label} vs {prev_label})"
    plot_df = plot_df.sort_values("delta_pts", ascending=True)

    fig = px.bar(
        plot_df,
        x="delta_pts",
        y="Label",
        orientation="h",
        color="Direction",
        color_discrete_map={"Improved": "#1b7a43", "Declined": "#c8102e"},
        text="delta_pts",
        title=chart_title,
        labels={"delta_pts": "Δ Points", "Label": ""},
    )
    fig.update_traces(texttemplate="%{text:+d}", textposition="outside")
    fig.add_vline(x=0, line_color="#1f2933", line_width=1)
    fig.update_layout(
        height=max(360, 26 * len(plot_df) + 80),
        margin=dict(l=10, r=40, t=45, b=10),
        legend_title_text="",
    )
    st.plotly_chart(fig, use_container_width=True)

    cols = ["rank"] + (["league"] if show_league_col else []) + [
        "team", "played", "position", "pos_prev", "delta_pos",
        "pts", "pts_prev", "delta_pts", "ppg", "delta_ppg", "gd", "delta_gd",
    ]
    disp = compared[cols].rename(columns={
        "rank": "#", "league": "League", "team": "Club", "played": "P",
        "position": f"Pos ({cur_label})", "pos_prev": f"Pos ({prev_label})", "delta_pos": "Δ Pos",
        "pts": f"Pts ({cur_label})", "pts_prev": f"Pts ({prev_label})", "delta_pts": "Δ Pts",
        "ppg": "PPG", "delta_ppg": "Δ PPG", "gd": "GD", "delta_gd": "Δ GD",
    })
    disp_view, crest_cfg = add_crest_and_link_columns(
        disp, "Club", "League" if show_league_col else league, crests
    )
    st.dataframe(
        disp_view,
        hide_index=True,
        use_container_width=True,
        height=table_height(len(disp_view), max_rows=100 if not show_league_col else 35),
        column_config={
            **crest_cfg,
            "Δ Pos": st.column_config.NumberColumn(format="%+d", help="Positive = climbed up the table"),
            "Δ Pts": st.column_config.NumberColumn(format="%+d"),
            "PPG": st.column_config.NumberColumn(format="%.2f"),
            "Δ PPG": st.column_config.NumberColumn(format="%+.2f"),
            "GD": st.column_config.NumberColumn(format="%+d"),
            "Δ GD": st.column_config.NumberColumn(format="%+d"),
        },
    )
    st.download_button(
        "Download table (CSV)",
        disp.to_csv(index=False).encode(),
        csv_name,
        "text/csv",
    )

    if not new_clubs.empty:
        with st.expander(f"Promoted / newly entered clubs not in {prev_label} ({len(new_clubs)})"):
            nc_cols = (["league"] if show_league_col else []) + ["team", "position", "played", "pts", "gd", "ppg"]
            nc_disp = new_clubs[nc_cols].rename(columns={
                "league": "League", "team": "Club", "position": "#",
                "played": "P", "pts": "Pts", "gd": "GD", "ppg": "PPG",
            })
            nc_view, nc_cfg = add_crest_and_link_columns(
                nc_disp, "Club", "League" if show_league_col else league, crests
            )
            st.dataframe(
                nc_view,
                hide_index=True,
                use_container_width=True,
                height=table_height(len(nc_view)),
                column_config={
                    **nc_cfg,
                    "GD": st.column_config.NumberColumn(format="%+d"),
                    "PPG": st.column_config.NumberColumn(format="%.2f"),
                },
            )


with tab_md:
    sub_m = matches if lg_arg is None else matches[matches["league"] == lg_arg]
    all_seasons = sorted(sub_m["season"].dropna().unique().tolist(), reverse=True)
    # Only offer seasons that have a prior season in the dataset
    valid_seasons = [s for s in all_seasons if mi.previous_season(s) in set(all_seasons)]

    c1, c2 = st.columns([1.0, 1.2])
    sel_season = c1.selectbox("Season", valid_seasons, index=0, key="mi_md_season")
    prev_s = mi.previous_season(sel_season)

    if lg_arg is None:
        max_mds = [
            mdt.max_matchday(matches, lg, sel_season, official_fx)
            for lg in league_list
            if not matches[(matches["league"] == lg) & (matches["season"] == sel_season)].empty
        ]
        max_md = min(max_mds) if max_mds else 0
    else:
        max_md = mdt.max_matchday(matches, lg_arg, sel_season, official_fx)

    if max_md == 0:
        data_gap(f"No matches available for {league} {sel_season}.")
    else:
        md_opts = list(range(max_md, 0, -1))
        sel_md = c2.selectbox(
            "Matchday",
            options=md_opts,
            index=0,
            format_func=lambda m: f"After Matchday {m}",
            key=f"mi_md_pick_{league}_{sel_season}",
        )
        comp_md, new_md = mi.same_matchday_yoy(matches, lg_arg, sel_season, sel_md, official_fixtures=official_fx)
        st.caption(f"Comparing **{sel_season}** vs **{prev_s}** after Matchday **{sel_md}**.")
        if official_fx is not None and sel_season in set(official_fx["season"]):
            fx_leagues = set(official_fx.loc[official_fx["season"] == sel_season, "league"])
            missing_fx = [lg for lg in (league_list if lg_arg is None else [lg_arg]) if lg not in fx_leagues]
            if lg_arg is None or lg_arg in fx_leagues:
                st.caption(OFFICIAL_NOTE)
            if missing_fx:
                st.caption(f"No official fixture calendar for {', '.join(missing_fx)}; matchdays there count each club's games played.")
        _render_comparison(
            comp_md,
            new_md,
            cur_label=sel_season,
            prev_label=prev_s,
            show_league_col=(lg_arg is None),
            csv_name=f"most_improved_{league.replace(' ', '_')}_{sel_season}_MD{sel_md}.csv",
        )

with tab_full:
    comp_seasons = mi.completed_seasons(tables, lg_arg)
    valid_full = [s for s in comp_seasons if mi.previous_season(s) in set(comp_seasons)]
    sel_full = st.selectbox("Completed season", valid_full, index=0, key="mi_full_season")
    prev_full = mi.previous_season(sel_full)
    comp_f, new_f = mi.full_season_yoy(tables, lg_arg, sel_full)
    st.caption(f"Comparing final standings of **{sel_full}** vs **{prev_full}**.")
    _render_comparison(
        comp_f,
        new_f,
        cur_label=sel_full,
        prev_label=prev_full,
        show_league_col=(lg_arg is None),
        csv_name=f"most_improved_{league.replace(' ', '_')}_{sel_full}_full.csv",
    )

    st.divider()
    st.subheader("Biggest single-season turnarounds in history (3-pt era, 1995-96 → present)")
    hist = mi.biggest_historical_turnarounds(tables, lg_arg, top_n=20, min_season="1995-96")
    if not hist.empty:
        h_cols = ["rank"] + (["league"] if lg_arg is None else []) + [
            "season", "prev_season", "team", "pos_prev", "position", "delta_pos",
            "pts_prev", "pts", "delta_pts", "delta_gd",
        ]
        h_disp = hist[h_cols].rename(columns={
            "rank": "#", "league": "League", "season": "Season", "prev_season": "Prev season",
            "team": "Club", "pos_prev": "Prev Pos", "position": "Pos", "delta_pos": "Δ Pos",
            "pts_prev": "Prev Pts", "pts": "Pts", "delta_pts": "Δ Pts", "delta_gd": "Δ GD",
        })
        h_view, h_cfg = add_crest_and_link_columns(
            h_disp, "Club", "League" if lg_arg is None else league, crests
        )
        st.dataframe(
            h_view,
            hide_index=True,
            use_container_width=True,
            height=table_height(len(h_view)),
            column_config={
                **h_cfg,
                "Δ Pos": st.column_config.NumberColumn(format="%+d"),
                "Δ Pts": st.column_config.NumberColumn(format="%+d"),
                "Δ GD": st.column_config.NumberColumn(format="%+d"),
            },
        )
