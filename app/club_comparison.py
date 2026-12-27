"""Club-to-Club Comparison page: side-by-side form, titles, finances, transfers, and H2H."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st
from utils import (
    PROCESSED,
    calendar_season_note,
    data_gap,
    eur_m,
    get_qp,
    load,
    load_json,
    page_header,
    set_qp,
    sort_leagues,
    table_height,
)

from soccer_story import club as club_mod
from soccer_story.european_h2h import combined_h2h_matches, h2h_summary_by_competition

page_header(
    "⚖️ Club Comparison",
    "Compare any two clubs across the covered leagues: form, titles, UCL status, revenue, TV rights, transfer spend, and head-to-head history.",
)

matches = load("matches.csv")
tables = load("league_tables.csv")
finances = load("laliga_finances.csv")
tv_rights = load("tv_rights.csv")
transfers = load("transfer_totals.csv")
ucl_standings = load("ucl_2026_27_standings.csv")
ucl_prize = load("ucl_prize_money.csv")
crests = load_json("club_crests.json")
europe_rev = load("club_revenues_europe.csv") if (PROCESSED / "club_revenues_europe.csv").exists() else pd.DataFrame()
european = load("european_matches.csv") if (PROCESSED / "european_matches.csv").exists() else pd.DataFrame()
cups = load("domestic_cup_h2h.csv") if (PROCESSED / "domestic_cup_h2h.csv").exists() else pd.DataFrame()

leagues = sort_leagues(matches["league"].dropna().unique().tolist())
latest_season = sorted(matches["season"].dropna().unique().tolist())[-1]


def _league_teams(lg: str) -> tuple[list[str], list[str]]:
    sub_cur = matches[(matches["league"] == lg) & (matches["season"] == latest_season)]
    cur = sorted(set(sub_cur["home"]) | set(sub_cur["away"]))
    sub_all = matches[matches["league"] == lg]
    all_t = sorted(set(sub_all["home"]) | set(sub_all["away"]))
    return cur, all_t


def _pick_club_index(options: list[str], preferred: list[str]) -> int:
    for name in preferred:
        if name in options:
            return options.index(name)
    return 0


qp_lg_fallback = get_qp("league")
qp_lg_a = get_qp("league_a", qp_lg_fallback)
qp_club_a = get_qp("club_a")
qp_lg_b = get_qp("league_b", qp_lg_fallback)
qp_club_b = get_qp("club_b")

col_a, col_b = st.columns(2)

with col_a:
    st.markdown("#### Club A")
    a1, a2 = st.columns([1.0, 1.3])
    idx_lg_a = leagues.index(qp_lg_a) if qp_lg_a in leagues else 0
    league_a = a1.selectbox("League A", leagues, index=idx_lg_a, key="cmp_league_a")
    cur_a, all_a = _league_teams(league_a)
    opts_a = all_a if (qp_club_a and qp_club_a in all_a and qp_club_a not in cur_a) else cur_a
    if "cmp_club_a" in st.session_state and st.session_state["cmp_club_a"] not in opts_a:
        del st.session_state["cmp_club_a"]
    pref_a = ([qp_club_a] if qp_club_a else []) + ["Valencia", "Arsenal", "Inter", "Bayern Munich", "Paris SG", "Benfica", "Ajax", "Galatasaray", "Flamengo"]
    club_a = a2.selectbox("Club A", opts_a, index=_pick_club_index(opts_a, pref_a), key="cmp_club_a")

with col_b:
    st.markdown("#### Club B")
    b1, b2 = st.columns([1.0, 1.3])
    idx_lg_b = leagues.index(qp_lg_b) if qp_lg_b in leagues else 0
    league_b = b1.selectbox("League B", leagues, index=idx_lg_b, key="cmp_league_b")
    cur_b, all_b = _league_teams(league_b)
    opts_b = all_b if (qp_club_b and qp_club_b in all_b and qp_club_b not in cur_b) else cur_b
    if "cmp_club_b" in st.session_state and st.session_state["cmp_club_b"] not in opts_b:
        del st.session_state["cmp_club_b"]
    pref_b = ([qp_club_b] if qp_club_b else []) + ["Real Madrid", "Barcelona", "Liverpool", "Juventus", "Dortmund", "Marseille", "Porto", "PSV Eindhoven", "Fenerbahçe", "Palmeiras"]
    club_b = b2.selectbox("Club B", opts_b, index=_pick_club_index(opts_b, pref_b), key="cmp_club_b")

set_qp(league_a=league_a, club_a=club_a, league_b=league_b, club_b=club_b)
calendar_season_note({league_a, league_b})


@st.cache_data
def _cached_titles(lg: str, team: str) -> list[str]:
    return club_mod.league_titles(tables, lg, team, completed_only=True, matches=matches)


all_canonical_26 = sorted(tables.loc[tables["season"] == latest_season, "team"].unique().tolist())


def _build_profile(lg: str, team: str, all_lg_teams: list[str]) -> dict:
    cur_df = tables[(tables["league"] == lg) & (tables["season"] == latest_season) & (tables["team"] == team)]
    cur_row = cur_df.iloc[0] if not cur_df.empty else None
    titles = _cached_titles(lg, team)
    slices = club_mod.recent_slices(matches, lg, team)
    sum10 = club_mod.summarize_games(slices["last_10"])
    ucl_info = club_mod.club_ucl_status(ucl_standings, ucl_prize, team, list(set(all_canonical_26 + all_lg_teams)))
    fin_df, tv_df = club_mod.club_revenue_history(finances, tv_rights, lg, team, all_lg_teams)
    tr_df = club_mod.club_transfer_history(transfers, lg, team, all_lg_teams)
    crest = club_mod.club_crest_url(crests, lg, team)

    # Unified revenue history: Deloitte Football Money League (EUR m) + LaLiga annual accounts (EUR k -> EUR m)
    rev_frames = []
    if not europe_rev.empty:
        er_sub = europe_rev[(europe_rev["league"] == lg) & (europe_rev["club"] == team)][["season", "revenue_eur_m", "source"]].dropna(subset=["revenue_eur_m"]).copy()
        if not er_sub.empty:
            er_sub["_prio"] = 0
            er_sub["source_short"] = "Deloitte Money League"
            rev_frames.append(er_sub[["season", "revenue_eur_m", "source_short", "_prio"]])
    if not fin_df.empty and "revenue" in fin_df.columns:
        f_sub = fin_df[["season", "revenue"]].dropna(subset=["revenue"]).copy()
        if not f_sub.empty:
            f_sub["revenue_eur_m"] = f_sub["revenue"] / 1e3
            f_sub["source_short"] = "LaLiga filings"
            f_sub["_prio"] = 1
            rev_frames.append(f_sub[["season", "revenue_eur_m", "source_short", "_prio"]])

    if rev_frames:
        rev_hist = (
            pd.concat(rev_frames, ignore_index=True)
            .sort_values(["season", "_prio"])
            .drop_duplicates(subset=["season"], keep="first")
            .drop(columns=["_prio"])
            .sort_values("season")
            .reset_index(drop=True)
        )
    else:
        rev_hist = pd.DataFrame(columns=["season", "revenue_eur_m", "source_short"])

    latest_rev = "–"
    if not rev_hist.empty:
        r = rev_hist.iloc[-1]
        latest_rev = f"€{float(r['revenue_eur_m']):,.1f}m ({r['season']} · {r['source_short']})"

    latest_tv = "–"
    if not tv_df.empty and "value_eur" in tv_df.columns:
        t_valid = tv_df.dropna(subset=["value_eur"]).sort_values("season")
        if not t_valid.empty:
            r = t_valid.iloc[-1]
            latest_tv = f"{eur_m(r['value_eur'])} ({r['season']})"

    spend_5y = "–"
    net_5y = "–"
    if not tr_df.empty:
        max_yr = int(tr_df["season"].max())
        recent_tr = tr_df[tr_df["season"] >= max_yr - 4]
        if not recent_tr.empty:
            spend_5y = eur_m(recent_tr["expenditure_eur"].sum())
            net_val = float(recent_tr["net_spend_eur"].sum())
            sign = "+" if net_val > 0 else ""
            net_5y = f"{sign}{eur_m(net_val)}"

    if ucl_info.get("in_current_ucl") and ucl_info.get("current_ucl"):
        u = ucl_info["current_ucl"]
        ucl_label = f"#{int(u['rank'])} ({int(u['points'])} pts · {int(u['played'])} P)"
    else:
        hist_n = len(ucl_info.get("historical_ucl_seasons", []))
        ucl_label = f"Not in 2026-27 ({hist_n} past UCL seasons)" if hist_n else "Not in 2026-27"

    return {
        "league": lg,
        "club": team,
        "cur": cur_row,
        "titles": titles,
        "sum10": sum10,
        "ucl_label": ucl_label,
        "fin_df": fin_df,
        "rev_hist": rev_hist,
        "tv_df": tv_df,
        "tr_df": tr_df,
        "crest": crest,
        "latest_rev": latest_rev,
        "latest_tv": latest_tv,
        "spend_5y": spend_5y,
        "net_5y": net_5y,
    }


prof_a = _build_profile(league_a, club_a, all_a)
prof_b = _build_profile(league_b, club_b, all_b)

# ---------- Header Banner ----------
st.divider()
ba, bb = st.columns(2)
for col, prof in ((ba, prof_a), (bb, prof_b)):
    with col:
        c_img, c_txt = st.columns([0.18, 0.82], vertical_alignment="center")
        with c_img:
            if prof["crest"]:
                st.image(prof["crest"], width=64)
        with c_txt:
            st.markdown(f"### {prof['club']}")
            cur = prof["cur"]
            if cur is not None:
                ppg = float(cur["pts"]) / max(int(cur["played"]), 1)
                st.caption(
                    f"{prof['league']} · #{int(cur['position'])} ({int(cur['pts'])} pts, {ppg:.2f} PPG) · "
                    f"{len(prof['titles'])} league titles"
                )
            else:
                st.caption(f"{prof['league']} · Historical club · {len(prof['titles'])} league titles")

# ---------- Side-by-Side Comparison KPI Table ----------
def _pos_str(p):
    c = p["cur"]
    return f"#{int(c['position'])} ({int(c['pts'])} pts in {int(c['played'])} P)" if c is not None else "Not in top flight"


def _ppg_str(p):
    c = p["cur"]
    return f"{float(c['pts']) / max(int(c['played']), 1):.2f}" if c is not None else "–"


def _gf_ga_str(p):
    c = p["cur"]
    return f"{int(c['gf'])} / {int(c['ga'])} (GD {int(c['gd']):+d})" if c is not None else "–"


def _form10_str(p):
    s = p["sum10"]
    if not s or s.get("played", 0) == 0:
        return "–"
    return f"{s['w']}-{s['d']}-{s['l']} ({s['ppg']:.2f} PPG · {s['form']})"


label_a = f"{club_a} ({league_a})" if club_a == club_b else club_a
label_b = f"{club_b} ({league_b})" if club_a == club_b else club_b

kpi_rows = [
    (f"{latest_season} position", _pos_str(prof_a), _pos_str(prof_b)),
    (f"{latest_season} PPG", _ppg_str(prof_a), _ppg_str(prof_b)),
    ("Goals For / Against (GD)", _gf_ga_str(prof_a), _gf_ga_str(prof_b)),
    ("Last 10 league games (W-D-L)", _form10_str(prof_a), _form10_str(prof_b)),
    ("Historical league titles", str(len(prof_a["titles"])), str(len(prof_b["titles"]))),
    ("UCL 2026-27 status", prof_a["ucl_label"], prof_b["ucl_label"]),
    ("Latest club revenue", prof_a["latest_rev"], prof_b["latest_rev"]),
    ("Latest TV rights", prof_a["latest_tv"], prof_b["latest_tv"]),
    ("5-year transfer spend (fees paid)", prof_a["spend_5y"], prof_b["spend_5y"]),
    ("5-year net transfer spend", prof_a["net_5y"], prof_b["net_5y"]),
]
kpi_df = pd.DataFrame(kpi_rows, columns=["Metric", label_a, label_b])
st.subheader("Side-by-side comparison")
st.dataframe(kpi_df, hide_index=True, use_container_width=True, height=table_height(len(kpi_df)))

# ---------- Overlaid Charts: Revenue & TV Rights ----------
st.subheader("Revenue & TV rights over time")
ch1, ch2 = st.columns(2)

with ch1:
    rev_parts = []
    for lbl, prof in ((label_a, prof_a), (label_b, prof_b)):
        rh = prof["rev_hist"]
        if not rh.empty:
            sub = rh[["season", "revenue_eur_m", "source_short"]].copy()
            sub["Club"] = lbl
            sub["Revenue (€M)"] = sub["revenue_eur_m"]
            rev_parts.append(sub[["season", "Club", "Revenue (€M)", "source_short"]])
    if rev_parts:
        rev_all = pd.concat(rev_parts, ignore_index=True).sort_values("season")
        fig_rev = px.line(
            rev_all,
            x="season",
            y="Revenue (€M)",
            color="Club",
            hover_data={"source_short": True, "Revenue (€M)": ":.1f"},
            markers=True,
            title="Club annual revenue (€M) — Deloitte Money League & LaLiga filings",
            labels={"season": "Season", "source_short": "Source"},
            color_discrete_sequence=["#1d4ed8", "#dc2626"],
        )
        fig_rev.update_layout(height=360, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
        st.plotly_chart(fig_rev, use_container_width=True)
    else:
        data_gap("Club revenue is available for Deloitte Football Money League clubs and 12 La Liga clubs.")

with ch2:
    tv_parts = []
    for lbl, prof in ((label_a, prof_a), (label_b, prof_b)):
        tdf = prof["tv_df"]
        if not tdf.empty and "value_eur" in tdf.columns:
            sub = tdf[["season", "value_eur"]].dropna().copy()
            sub["Club"] = lbl
            sub["TV Rights (€M)"] = sub["value_eur"] / 1e6
            tv_parts.append(sub[["season", "Club", "TV Rights (€M)"]])
    if tv_parts:
        tv_all = pd.concat(tv_parts, ignore_index=True).sort_values("season")
        fig_tv = px.line(
            tv_all,
            x="season",
            y="TV Rights (€M)",
            color="Club",
            markers=True,
            title="Broadcast / TV rights (€M)",
            labels={"season": "Season"},
            color_discrete_sequence=["#1d4ed8", "#dc2626"],
        )
        fig_tv.update_layout(height=360, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
        st.plotly_chart(fig_tv, use_container_width=True)
    else:
        data_gap("Broadcast TV rights distributions are currently available for La Liga & Segunda clubs.")

# ---------- Overlaid Chart: Transfer Spending Over Time ----------
st.subheader("Transfer spending over time")
tr_parts = []
for lbl, prof in ((label_a, prof_a), (label_b, prof_b)):
    trdf = prof["tr_df"]
    if not trdf.empty:
        sub = trdf.groupby("season_label", as_index=False)[["expenditure_eur", "income_eur", "net_spend_eur"]].sum()
        sub["Club"] = lbl
        sub["Spent (€M)"] = sub["expenditure_eur"] / 1e6
        sub["Net Spend (€M)"] = sub["net_spend_eur"] / 1e6
        tr_parts.append(sub)

if tr_parts:
    tr_all = pd.concat(tr_parts, ignore_index=True).sort_values("season_label")
    tr_metric = st.radio(
        "Transfer metric",
        ["Spent (€M)", "Net Spend (€M)"],
        horizontal=True,
        key="cmp_tr_metric",
    )
    fig_tr = px.bar(
        tr_all,
        x="season_label",
        y=tr_metric,
        color="Club",
        barmode="group",
        title=f"Annual transfer {tr_metric.lower()} by season",
        labels={"season_label": "Season"},
        color_discrete_sequence=["#1d4ed8", "#dc2626"],
    )
    if tr_metric == "Net Spend (€M)":
        fig_tr.add_hline(y=0, line_color="#475569", line_width=1)
    fig_tr.update_layout(height=380, margin=dict(l=10, r=10, t=40, b=10), legend_title_text="")
    st.plotly_chart(fig_tr, use_container_width=True)
else:
    data_gap("No Transfermarkt spending records found for either selected club.")

# ---------- Direct Head-to-Head Snapshot ----------
EUROPEAN_COVERAGE_NOTE = (
    "Includes domestic league meetings, domestic cup meetings (Copa del Rey, FA Cup, EFL Cup, Coppa Italia, "
    "DFB-Pokal, Coupe de France, Taça de Portugal, KNVB Beker, Copa do Brasil; ESPN coverage) plus UEFA competitions: "
    "Champions League / European Cup 1955–2027, "
    "Europa League / UEFA Cup 1971–2027 (excluding the Inter-Cities Fairs Cup), and Conference League 2021–2027. "
    "A tie decided on penalties keeps its recorded score, so it counts as a draw on the scoreline."
)

if club_a == club_b:
    st.info("Select two different clubs to view their Head-to-Head record.")
else:
    meetings = combined_h2h_matches(matches, european, club_a, club_b, cup_matches_df=cups)
    if meetings.empty:
        if league_a == league_b:
            st.info(f"No league, domestic cup or UEFA competition meetings found between {club_a} and {club_b}.")
        else:
            st.info(
                f"{club_a} ({league_a}) and {club_b} ({league_b}) have no recorded meetings "
                "in the domestic leagues, domestic cups or in the UEFA Champions League, Europa League, or Conference League."
            )
    else:
        summary = h2h_summary_by_competition(meetings, club_a, club_b)
        total = summary.iloc[-1]
        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Meetings", f"{int(total['meetings']):,}")
        h2.metric(f"{club_a} wins", f"{int(total['club_a_wins']):,}", f"{int(total['club_a_goals']):,} goals", delta_color="off")
        h3.metric("Draws", f"{int(total['draws']):,}")
        h4.metric(f"{club_b} wins", f"{int(total['club_b_wins']):,}", f"{int(total['club_b_goals']):,} goals", delta_color="off")

        st.markdown("**Breakdown by Competition**")
        summ_disp = summary.rename(columns={
            "competition": "Competition",
            "meetings": "Meetings",
            "club_a_wins": f"{club_a} wins",
            "draws": "Draws",
            "club_b_wins": f"{club_b} wins",
            "club_a_goals": f"{club_a} goals",
            "club_b_goals": f"{club_b} goals",
        })
        st.dataframe(summ_disp, hide_index=True, use_container_width=True, height=table_height(len(summ_disp)))

        last5 = meetings.head(5).copy()
        last5["Date"] = pd.to_datetime(last5["date"]).dt.strftime("%Y-%m-%d")
        last5["Score"] = last5["home_goals"].astype(int).astype(str) + " – " + last5["away_goals"].astype(int).astype(str)
        last5["Round"] = last5["round"].fillna("").astype(str).replace("", "–")
        last5_disp = last5[["Date", "season", "competition", "Round", "home", "Score", "away"]].rename(
            columns={"season": "Season", "competition": "Competition", "home": "Home", "away": "Away"}
        )
        st.caption("Last 5 meetings, most recent first" if len(meetings) > 5 else "All meetings, most recent first")
        st.dataframe(last5_disp, hide_index=True, use_container_width=True, height=table_height(len(last5_disp)))
    st.caption(EUROPEAN_COVERAGE_NOTE)
