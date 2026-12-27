"""Overview live matchweek hub for Soccer Story (Soccerdash)."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from utils import (
    PROCESSED,
    add_crest_and_link_columns,
    calendar_season_note,
    load,
    load_json,
    page_header,
    sort_leagues,
    table_height,
)

from soccer_story import club as club_mod
from soccer_story import overview as ov

page_header(
    "Soccer Story",
    "Live matchweek hub — upcoming fixtures, biggest movers, tightest races, and league analytics.",
)

matches = load("matches.csv")
tables = load("league_tables.csv")
pts = load("points_by_matchday.csv")
ucl = load("ucl_prize_money.csv")
fin = load("laliga_finances.csv")
transfers = load("transfer_totals.csv")
tv = load("tv_rights.csv")
crests = load_json("club_crests.json")
official_fx = load("fixtures_2026_27.csv") if (PROCESSED / "fixtures_2026_27.csv").exists() else None

latest_season = sorted(matches["season"].dropna().unique().tolist())[-1]
leagues = sort_leagues(matches["league"].dropna().unique().tolist())
m_cur = matches[matches["season"] == latest_season].copy()
m_cur["date"] = pd.to_datetime(m_cur["date"])
latest_date_str = m_cur["date"].max().strftime("%b %d, %Y") if not m_cur.empty else "–"

# ---------- Top KPI Strip ----------
k1, k2, k3, k4 = st.columns(4)
k1.metric("Leagues", f"{len(leagues)}", " · ".join(leagues[:3]) + (f" + {len(leagues) - 3} more" if len(leagues) > 3 else ""),
          help=" · ".join(leagues))
k2.metric("Total league matches", f"{len(matches):,}", f"{pts.groupby(['league', 'season']).ngroups} league-seasons")
k3.metric("Current season", latest_season, f"{len(m_cur):,} matches played so far")
k4.metric("Latest match date", latest_date_str, "Source: football-data.co.uk")

# ---------- Tightest Races Right Now ----------
@st.cache_data
def _cached_races(season: str) -> dict:
    return ov.tightest_races_snapshot(tables, matches, pts, season=season)


@st.cache_data
def _cached_movers(season: str):
    return ov.biggest_movers_snapshot(matches, official_fx, season=season, top_n=5)


races = _cached_races(latest_season)
st.subheader(f"Tightest races right now ({latest_season})")
r1, r2, r3 = st.columns(3)

tt = races["tightest_title"]
if tt:
    gap_txt = "Level on points" if tt["Title Gap"] == 0 else f"{int(tt['Title Gap'])} pt gap"
    r1.metric("Tightest title race", f"{tt['League']} · {gap_txt}", f"{tt['Leader']} vs {tt['2nd']}")
else:
    r1.metric("Tightest title race", "–")

tr = races["tightest_relegation"]
if tr:
    rgap = int(tr["Relegation Gap"])
    rgap_txt = "Level on points" if rgap == 0 else f"{rgap} pt gap"
    r2.metric("Tightest relegation battle", f"{tr['League']} · {rgap_txt}", tr["Relegation Cutoff"])
else:
    r2.metric("Tightest relegation battle", "–")

me = races["most_entertaining"]
if me:
    r3.metric(
        f"Most entertaining ({latest_season})",
        f"{me['League']}",
        f"Entertainment Index {me['Entertainment (0–100)']:.1f} / 100",
    )
else:
    r3.metric(f"Most entertaining ({latest_season})", "–")

races_df = races["races_df"]
if not races_df.empty:
    st.dataframe(
        races_df,
        hide_index=True,
        use_container_width=True,
        height=table_height(len(races_df)),
        column_config={
            "Title Gap": st.column_config.NumberColumn("Title gap (pts)", format="%d"),
            "Relegation Gap": st.column_config.NumberColumn("Rel. gap (pts)", format="%d"),
            "Entertainment (0–100)": st.column_config.NumberColumn(format="%.1f"),
        },
    )

    done = races.get("completed_leagues") or []
    if done and len(done) < len(races_df):
        st.caption(f"Season already complete for {', '.join(done)}; completed leagues are left out of the headline races above.")
    calendar_season_note(races_df["League"].tolist())

# ---------- This Week's Upcoming Fixtures ----------
st.subheader("This week's upcoming fixtures")
upcoming = ov.upcoming_matchday_fixtures(official_fx, matches, season=latest_season) if official_fx is not None else {}
if upcoming:
    fx_leagues = sort_leagues(list(upcoming.keys()))
    fx_tabs = st.tabs(fx_leagues)
    for tab, lg in zip(fx_tabs, fx_leagues):
        with tab:
            fdf = upcoming[lg].copy()
            md_num = int(fdf["matchday"].iloc[0])
            date_min, date_max = fdf["date"].min(), fdf["date"].max()
            st.caption(f"**{lg} — Matchday {md_num}** · {date_min} to {date_max} ({len(fdf)} fixtures)")
            disp_fx = pd.DataFrame({
                "Date": fdf["date"],
                "MD": fdf["matchday"],
                "Home Crest": [club_mod.club_crest_url(crests, lg, t) for t in fdf["home_team"]],
                "Home": fdf["home_team"],
                "Away Crest": [club_mod.club_crest_url(crests, lg, t) for t in fdf["away_team"]],
                "Away": fdf["away_team"],
            })
            st.dataframe(
                disp_fx,
                hide_index=True,
                use_container_width=True,
                height=table_height(len(disp_fx)),
                column_config={
                    "Home Crest": st.column_config.ImageColumn("", width="small"),
                    "Away Crest": st.column_config.ImageColumn("", width="small"),
                    "MD": st.column_config.NumberColumn("MD", width="small", format="MD %d"),
                },
            )
else:
    st.info("No upcoming 2026-27 fixtures remaining in fixtures_2026_27.csv.")
fx_covered = set(official_fx["league"]) if official_fx is not None and not official_fx.empty else set()
no_fx = [lg for lg in leagues if lg not in fx_covered]
if no_fx:
    st.caption(f"No official fixture feed is available for {', '.join(no_fx)}.")

# ---------- Biggest Movers (2026-27 vs Last Season) ----------
risers, fallers, common_md = _cached_movers(latest_season)
st.subheader(f"Biggest movers ({latest_season} vs last season · after Matchday {common_md})")
if not risers.empty:
    m_left, m_right = st.columns(2)

    def _fmt_movers(df_m: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
        raw = df_m[["league", "team", "position", "pts", "delta_pts", "delta_pos"]].rename(columns={
            "league": "League", "team": "Club", "position": "Pos",
            "pts": "Pts", "delta_pts": "Δ Pts", "delta_pos": "Δ Pos",
        })
        view, ccfg = add_crest_and_link_columns(raw, "Club", "League", crests)
        cfg = {
            **ccfg,
            "Δ Pts": st.column_config.NumberColumn(format="%+d"),
            "Δ Pos": st.column_config.NumberColumn(format="%+d"),
        }
        return view, cfg

    with m_left:
        st.markdown("##### Top 5 risers")
        r_view, r_cfg = _fmt_movers(risers)
        st.dataframe(r_view, hide_index=True, use_container_width=True, height=table_height(len(r_view)), column_config=r_cfg)

    with m_right:
        st.markdown("##### Top 5 fallers")
        f_view, f_cfg = _fmt_movers(fallers)
        st.dataframe(f_view, hide_index=True, use_container_width=True, height=table_height(len(f_view)), column_config=f_cfg)
else:
    st.info("Same-matchday movers are not available yet for the current season.")

# ---------- Coverage & Dashboard Guide ----------
with st.expander(f"{latest_season} league match coverage & data status", expanded=False):
    cov_rows = []
    for lg in leagues:
        sub = m_cur[m_cur["league"] == lg]
        if sub.empty:
            continue
        teams = set(sub["home"]) | set(sub["away"])
        counts = pd.concat([sub["home"], sub["away"]]).value_counts()
        md_min, md_max = int(counts.min()), int(counts.max())
        md_label = f"MD {md_max}" if md_min == md_max else f"MD {md_min}–{md_max}"
        cov_rows.append({
            "League": lg,
            "Clubs": len(teams),
            "Matches played": len(sub),
            "Matchdays": md_label,
            "Latest match date": sub["date"].max().strftime("%Y-%m-%d"),
        })
    cov_df = pd.DataFrame(cov_rows)
    st.dataframe(cov_df, hide_index=True, use_container_width=True, height=table_height(len(cov_df)))

    status = pd.DataFrame([
        ["League matches", "football-data.co.uk (1993-94 → today) + jalapic/engsoccerdata (older seasons)", f"ENG 1888-89, ESP 1928-29, ITA 1929-30, FRA 1932-33, GER 1963-64, NED 1993-94, POR 1994-95, TUR 1994-95, BRA 2012 → {latest_date_str}", "Real", "Top flights only; war years missing; Brazil calendar-year seasons labelled by start year"],
        ["UCL prize money per club", "moneycoefficient.com (Internet Archive) to 2019-20; UEFA distribution reports from 2020-21", f"{ucl.season.min()} → {ucl.season.max()}", "Real", "No component breakdown from 2020-21; 2025-26 missing"],
        ["UCL 2026-27 predictions", "UEFA public match & standings feed + Monte Carlo model", "League phase MD 1–6 results", "Real results, modelled future", "Model ignores injuries and squad changes"],
        ["Transfer spending", "Transfermarkt via footballdb pipeline (snapshot 25 Oct 2026)", f"{transfers.competition.nunique()} leagues · 1992-93 → 2026-27", "Real (snapshot)", "Not refreshed automatically"],
        ["La Liga club accounts", "Club annual accounts (PDF), hand-checked extraction", f"{len(fin)} club-seasons · {fin.club.nunique()} clubs", "Real", "12 La Liga clubs; some figures from OCR"],
        ["TV rights", "LaLiga official broadcast distribution reports", f"{tv.season.min()} → {tv.season.max()}", "Real", "La Liga & Segunda; other leagues not yet included"],
    ], columns=["Dataset", "Source", "Coverage", "Data", "Known gaps"])
    st.dataframe(status, hide_index=True, use_container_width=True, height=table_height(len(status)))
