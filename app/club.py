"""Club Summary page: crest, rivals, form, revenue, transfer spend, titles, UCL status, recent games."""
import pandas as pd
import plotly.express as px
import streamlit as st
from utils import PROCESSED, calendar_season_note, data_gap, eur_m, get_qp, load, load_json, page_header, set_qp, sort_leagues, table_height

from soccer_story import club as club_mod
from soccer_story import cups

page_header(
    "🏟️ Club Summary",
    "Club crest, current form, table & historical rivals, league titles (historical rules), UCL status, revenue, transfer spend, and recent results.",
)

matches = load("matches.csv")
tables = load("league_tables.csv")
finances = load("laliga_finances.csv")
tv_rights = load("tv_rights.csv")
transfers = load("transfer_totals.csv")
ucl_standings = load("ucl_2026_27_standings.csv")
ucl_prize = load("ucl_prize_money.csv")
crests = load_json("club_crests.json")
cup_matches = load("cup_matches.csv") if (PROCESSED / "cup_matches.csv").exists() else pd.DataFrame()
europe_rev = load("club_revenues_europe.csv") if (PROCESSED / "club_revenues_europe.csv").exists() else pd.DataFrame()

leagues = sort_leagues(matches["league"].dropna().unique().tolist())

qp_league = get_qp("league")
qp_club = get_qp("club")
lg_default_idx = leagues.index(qp_league) if (qp_league in leagues) else 0

c1, c2, c3 = st.columns([1.2, 1.4, 1.2])
league = c1.selectbox(
    "League",
    leagues,
    index=lg_default_idx,
    key="club_league",
)

latest_season = sorted(matches.loc[matches["league"] == league, "season"].dropna().unique().tolist())[-1]
current_teams = sorted(
    set(matches[(matches["league"] == league) & (matches["season"] == latest_season)]["home"])
    | set(matches[(matches["league"] == league) & (matches["season"] == latest_season)]["away"])
)
all_league_teams = sorted(
    set(matches[matches["league"] == league]["home"]) | set(matches[matches["league"] == league]["away"])
)

hist_default = bool(qp_club and qp_club in all_league_teams and qp_club not in current_teams)
show_historical = c3.checkbox("Include historical clubs", value=hist_default, key="club_hist_toggle")
club_options = all_league_teams if show_historical else current_teams

# Ensure session_state does not hold a club from a previously selected league
if "club_name" in st.session_state and st.session_state["club_name"] not in club_options:
    del st.session_state["club_name"]

default_idx = 0
if qp_club and qp_club in club_options and (qp_league is None or qp_league == league):
    default_idx = club_options.index(qp_club)
else:
    for pref in ("Valencia", "Real Madrid", "Arsenal", "Inter", "Bayern Munich", "Paris SG",
                 "Benfica", "Ajax", "Galatasaray", "Flamengo"):
        if pref in club_options:
            default_idx = club_options.index(pref)
            break
club = c2.selectbox("Club", club_options, index=default_idx, key="club_name")
set_qp(league=league, club=club)
calendar_season_note(league)


@st.cache_data
def _cached_titles(lg: str, team: str) -> list[str]:
    return club_mod.league_titles(tables, lg, team, completed_only=True, matches=matches)


cur_row_df = tables[(tables["league"] == league) & (tables["season"] == latest_season) & (tables["team"] == club)]
titles = _cached_titles(league, club)
first_season_in_data = tables.loc[tables["league"] == league, "season"].min()
last_completed = sorted(
    tables.loc[(tables["league"] == league) & (tables["season"] < latest_season), "season"].unique()
)[-1]
_cur_tbl = tables[(tables["league"] == league) & (tables["season"] == latest_season)]
if not _cur_tbl.empty and int(_cur_tbl["played"].min()) >= 2 * (len(_cur_tbl) - 1):
    last_completed = latest_season

all_canonical_26 = sorted(tables.loc[tables["season"] == latest_season, "team"].unique().tolist())
ucl_info = club_mod.club_ucl_status(ucl_standings, ucl_prize, club, list(set(all_canonical_26 + all_league_teams)))
fin_df, tv_df = club_mod.club_revenue_history(finances, tv_rights, league, club, all_league_teams)
eu_rev_df = (
    europe_rev[(europe_rev["league"] == league) & (europe_rev["club"] == club)]
    .sort_values("season", ascending=False)
    .reset_index(drop=True)
    if not europe_rev.empty
    else pd.DataFrame()
)
tr_df = club_mod.club_transfer_history(transfers, league, club, all_league_teams)
slices = club_mod.recent_slices(matches, league, club)
sum10 = club_mod.summarize_games(slices["last_10"])
crest_url = club_mod.club_crest_url(crests, league, club)

# Club identity banner with crest
if crest_url:
    h_img, h_txt = st.columns([0.11, 0.89], vertical_alignment="center")
    with h_img:
        st.image(crest_url, width=72)
    with h_txt:
        st.markdown(f"## {club}")
        st.caption(f"{league} · {latest_season} season" + (f" · #{int(cur_row_df.iloc[0]['position'])} in table" if not cur_row_df.empty else " · Historical club"))
else:
    st.markdown(f"## {club}")
    st.caption(f"{league} · {latest_season} season (club crest not in dataset)")

k1, k2, k3, k4, k5 = st.columns(5)
if not cur_row_df.empty:
    r = cur_row_df.iloc[0]
    k1.metric(
        f"{latest_season} position",
        f"#{int(r['position'])}",
        f"{int(r['pts'])} pts · {int(r['played'])} P · GD {int(r['gd']):+d}",
    )
else:
    k1.metric(f"{latest_season} position", "Not in top flight", f"Not in {league} {latest_season}")

k2.metric(
    "League titles",
    f"{len(titles)}",
    f"{first_season_in_data} → {last_completed}",
)

if ucl_info["in_current_ucl"]:
    u = ucl_info["current_ucl"]
    k3.metric(
        "Champions League (2026-27)",
        f"Yes (#{int(u['rank'])})",
        f"{int(u['points'])} pts ({int(u['won'])}W-{int(u['drawn'])}D-{int(u['lost'])}L)",
    )
else:
    k3.metric(
        "Champions League (2026-27)",
        "No",
        f"{len(ucl_info['historical_ucl_seasons'])} seasons in 2003–25 UCL data",
    )

if not fin_df.empty and pd.notna(fin_df.iloc[0]["revenue"]):
    rev_eur = float(fin_df.iloc[0]["revenue"]) * 1_000.0
    k4.metric("Latest revenue", eur_m(rev_eur), f"LaLiga filings ({fin_df.iloc[0]['season']})")
elif not eu_rev_df.empty and pd.notna(eu_rev_df.iloc[0]["revenue_eur_m"]):
    k4.metric("Latest revenue", f"€{float(eu_rev_df.iloc[0]['revenue_eur_m']):,.1f}m", f"Deloitte Money League ({eu_rev_df.iloc[0]['season']})")
elif not tv_df.empty and pd.notna(tv_df.iloc[0]["value_eur"]):
    k4.metric("Latest revenue", "Not in dataset", f"TV rights: {eur_m(float(tv_df.iloc[0]['value_eur']))} ({tv_df.iloc[0]['season']})")
else:
    k4.metric("Latest revenue", "Not in dataset", "Covered via Deloitte Money League & 12 La Liga filings")

if not tr_df.empty:
    t0 = tr_df.iloc[0]
    k5.metric(
        f"Transfer spend ({t0['season_label']})",
        eur_m(float(t0["expenditure_eur"])),
        f"Net: {eur_m(float(t0['net_spend_eur']))}",
    )
else:
    k5.metric("Recent transfer spend", "Not in dataset", "No Transfermarkt record matched")

if titles:
    st.caption(
        f"**{league} title seasons ({len(titles)}, computed with each era's 2-pt / 3-pt win rules & tiebreakers):** "
        + ", ".join(titles)
    )

st.divider()

col_form, col_rivals = st.columns([1.05, 1.35])
with col_form:
    st.subheader("Current form")
    if sum10["played"] > 0:
        f_a, f_b, f_c = st.columns(3)
        f_a.metric("Last 10 record", f"{sum10['w']}W-{sum10['d']}D-{sum10['l']}L", f"{sum10['pts']} pts ({sum10['ppg']:.2f} PPG)")
        f_b.metric("Last 10 goals", f"{sum10['gf']}–{sum10['ga']}", f"GD {sum10['gd']:+d}")
        f_c.metric("Last 5 form", " ".join(sum10["form"].split()[-5:]), "Oldest → Latest")
        st.caption(f"Full last-10 sequence (oldest → latest): **{sum10['form']}**")
    else:
        data_gap(f"No matches found for {club} in {league}.")

with col_rivals:
    st.subheader("Current rivals")
    tab_tbl, tab_h2h = st.tabs([f"{latest_season} table rivals", "Historical head-to-head rivals"])
    with tab_tbl:
        triv = club_mod.current_table_rivals(tables, league, latest_season, club, window=2)
        if triv.empty:
            st.info(f"{club} is not in {league} {latest_season} standings.")
        else:
            gap_col = f"{club} gap"
            triv_disp = triv.rename(columns={
                "position": "#", "team": "Club", "played": "P", "w": "W", "d": "D", "l": "L",
                "gd": "GD", "pts": "Pts", "pts_diff": gap_col,
            })
            st.dataframe(
                triv_disp,
                hide_index=True,
                use_container_width=True,
                height=table_height(len(triv_disp)),
                column_config={
                    "GD": st.column_config.NumberColumn(format="%+d"),
                    gap_col: st.column_config.NumberColumn(
                        format="%+d",
                        help=f"{club} points minus rival points (negative = deficit behind rival, positive = lead over rival).",
                    ),
                },
            )
    with tab_h2h:
        hriv = club_mod.historical_h2h_rivals(matches, league, club, top_n=6)
        if hriv.empty:
            st.info("No historical head-to-head matches found.")
        else:
            hriv_disp = hriv.rename(columns={
                "opponent": "Rival", "played": "P", "w": "W", "d": "D", "l": "L",
                "gf": "GF", "ga": "GA", "gd": "GD", "win_pct": "Win %",
            })
            st.dataframe(
                hriv_disp,
                hide_index=True,
                use_container_width=True,
                height=table_height(len(hriv_disp)),
                column_config={
                    "GD": st.column_config.NumberColumn(format="%+d"),
                    "Win %": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )

st.divider()

st.subheader("Recent matches")
t10, t6h, t6a = st.tabs(["Last 10 games", "Last 6 home games", "Last 6 away games"])


def _render_games_tab(df: pd.DataFrame, label: str) -> None:
    if df.empty:
        st.info(f"No {label.lower()} found for {club} in {league}.")
        return
    s = club_mod.summarize_games(df)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Record", f"{s['w']}W-{s['d']}D-{s['l']}L")
    m2.metric("Points", f"{s['pts']} ({s['ppg']:.2f} PPG)")
    m3.metric("Goals", f"{s['gf']}–{s['ga']} (GD {s['gd']:+d})")
    m4.metric("Form (oldest → latest)", s["form"])
    shown = df.assign(Date=df["date"].dt.strftime("%Y-%m-%d"))[
        ["Date", "season", "venue", "opponent", "score", "result", "pts"]
    ].rename(columns={
        "season": "Season", "venue": "H/A", "opponent": "Opponent",
        "score": "Score", "result": "Res", "pts": "Pts",
    })
    st.dataframe(shown, hide_index=True, use_container_width=True, height=table_height(len(shown)))


with t10:
    _render_games_tab(slices["last_10"], "Last 10 games")
with t6h:
    _render_games_tab(slices["last_6_home"], "Last 6 home games")
with t6a:
    _render_games_tab(slices["last_6_away"], "Last 6 away games")

st.divider()

st.subheader("UCL & domestic cup record")
cup_sum = cups.club_cup_summary(cup_matches, club) if not cup_matches.empty else pd.DataFrame()
cup_games = cups.club_cup_matches(cup_matches, club) if not cup_matches.empty else pd.DataFrame()
if cup_sum.empty:
    st.info(f"No 2025-26 or 2026-27 UCL or domestic cup matches recorded for {club}.")
else:
    cs_disp = cup_sum[
        ["season", "competition", "played", "w", "d", "l", "gf", "ga", "gd", "upcoming", "latest_round"]
    ].rename(columns={
        "season": "Season",
        "competition": "Competition",
        "played": "P",
        "w": "W",
        "d": "D",
        "l": "L",
        "gf": "GF",
        "ga": "GA",
        "gd": "GD",
        "upcoming": "Upcoming",
        "latest_round": "Latest round",
    })
    st.dataframe(
        cs_disp,
        hide_index=True,
        use_container_width=True,
        height=table_height(len(cs_disp)),
        column_config={"GD": st.column_config.NumberColumn(format="%+d")},
    )
    if not cup_games.empty:
        cg = cup_games.head(15).copy()
        cg["Score"] = cg.apply(
            lambda r: f"{int(r['home_goals'])}–{int(r['away_goals'])}"
            if r["status"] == "completed" and pd.notna(r["home_goals"]) and pd.notna(r["away_goals"])
            else "Scheduled",
            axis=1,
        )
        cg_disp = cg[
            ["date", "season", "competition", "round", "venue", "opponent", "Score", "result", "status"]
        ].rename(columns={
            "date": "Date",
            "season": "Season",
            "competition": "Competition",
            "round": "Round",
            "venue": "H/A",
            "opponent": "Opponent",
            "result": "Res",
            "status": "Status",
        })
        st.caption("Recent & upcoming cup fixtures (up to 15)")
        st.dataframe(cg_disp, hide_index=True, use_container_width=True, height=table_height(len(cg_disp)))

st.divider()

col_tr, col_rev = st.columns(2)

with col_tr:
    st.subheader("Recent transfer spend")
    if tr_df.empty:
        data_gap(f"No Transfermarkt spending records matched for {club} in {league}.")
    else:
        recent_tr = tr_df.head(10).sort_values("season")
        chart_df = pd.DataFrame({
            "Season": recent_tr["season_label"],
            "Expenditure (€m)": recent_tr["expenditure_eur"] / 1e6,
            "Income (€m)": recent_tr["income_eur"] / 1e6,
            "Net spend (€m)": recent_tr["net_spend_eur"] / 1e6,
        })
        fig = px.bar(
            chart_df,
            x="Season",
            y=["Expenditure (€m)", "Income (€m)"],
            barmode="group",
            color_discrete_map={"Expenditure (€m)": "#c8102e", "Income (€m)": "#2b6cb0"},
        )
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10), legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)
        tr_tbl = recent_tr.sort_values("season", ascending=False)[
            ["season_label", "expenditure_eur", "income_eur", "net_spend_eur"]
        ].assign(
            expenditure_eur=lambda d: d["expenditure_eur"] / 1e6,
            income_eur=lambda d: d["income_eur"] / 1e6,
            net_spend_eur=lambda d: d["net_spend_eur"] / 1e6,
        ).rename(columns={
            "season_label": "Season",
            "expenditure_eur": "Spend (€m)",
            "income_eur": "Income (€m)",
            "net_spend_eur": "Net (€m)",
        })
        st.dataframe(
            tr_tbl,
            hide_index=True,
            use_container_width=True,
            height=table_height(len(tr_tbl)),
            column_config={
                "Spend (€m)": st.column_config.NumberColumn(format="€%.1fm"),
                "Income (€m)": st.column_config.NumberColumn(format="€%.1fm"),
                "Net (€m)": st.column_config.NumberColumn(format="€%+.1fm"),
            },
        )

with col_rev:
    st.subheader("Revenue & TV rights")
    if not fin_df.empty:
        fin_plot = fin_df.sort_values("season")
        series_frames = [
            pd.DataFrame({
                "Season": fin_plot["season"],
                "Amount (€m)": fin_plot["revenue"] / 1e3,
                "Series": "Total revenue",
            })
        ]
        if not tv_df.empty:
            tv_plot = tv_df.sort_values("season")
            series_frames.append(
                pd.DataFrame({
                    "Season": tv_plot["season"],
                    "Amount (€m)": tv_plot["value_eur"] / 1e6,
                    "Series": "TV rights",
                })
            )
        rev_chart = pd.concat(series_frames, ignore_index=True).sort_values("Season")
        fig_r = px.line(
            rev_chart,
            x="Season",
            y="Amount (€m)",
            color="Series",
            markers=True,
            color_discrete_map={"Total revenue": "#1f2933", "TV rights": "#1f77b4"},
            labels={"Amount (€m)": "€m", "Series": ""},
        )
        fig_r.update_layout(
            height=300,
            margin=dict(l=10, r=10, t=30, b=10),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(fig_r, use_container_width=True)
        fin_shown = fin_df[["season", "revenue", "wages", "ebitda", "net_profit"]].copy()
        for col in ("revenue", "wages", "ebitda", "net_profit"):
            fin_shown[col] = (fin_shown[col] / 1e3).round(1)
        fin_shown = fin_shown.rename(columns={
            "season": "Season", "revenue": "Revenue (€m)", "wages": "Wages (€m)",
            "ebitda": "EBITDA (€m)", "net_profit": "Net profit (€m)",
        })
        st.dataframe(fin_shown, hide_index=True, use_container_width=True, height=table_height(len(fin_shown)))
    elif not eu_rev_df.empty:
        eu_plot = eu_rev_df.sort_values("season")
        fig_eu = px.line(
            eu_plot,
            x="season",
            y="revenue_eur_m",
            markers=True,
            labels={"season": "Season", "revenue_eur_m": "Revenue (€m)"},
            title="European club revenue (Deloitte Football Money League)",
        )
        fig_eu.update_layout(height=300, margin=dict(l=10, r=10, t=35, b=10))
        st.plotly_chart(fig_eu, use_container_width=True)
        eu_tbl = eu_rev_df[["season", "revenue_eur_m", "source"]].rename(columns={
            "season": "Season",
            "revenue_eur_m": "Revenue (€m)",
            "source": "Source",
        })
        st.dataframe(
            eu_tbl,
            hide_index=True,
            use_container_width=True,
            height=table_height(len(eu_tbl), max_rows=12),
            column_config={"Revenue (€m)": st.column_config.NumberColumn(format="€%.1fm")},
        )
        st.caption("Source: Deloitte Football Money League (verified top-earning European clubs; unranked seasons are omitted, never estimated).")
    elif not tv_df.empty:
        st.info(f"Full club annual accounts are only in the dataset for 12 La Liga clubs (and Deloitte Money League top earners). Showing {league} TV rights distribution instead.")
        tv_plot = tv_df.sort_values("season")
        fig_tv = px.line(
            tv_plot.assign(tv_m=tv_plot["value_eur"] / 1e6),
            x="season", y="tv_m", markers=True,
            labels={"season": "Season", "tv_m": "TV rights (€m)"},
        )
        fig_tv.update_layout(height=300, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_tv, use_container_width=True)
    else:
        data_gap(
            f"No Deloitte Football Money League, annual accounts, or TV rights revenue data available for {club}."
        )
