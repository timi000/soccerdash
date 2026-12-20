"""Overview page for Soccer Story (Soccerdash)."""
import pandas as pd
import streamlit as st
from utils import load, page_header, sort_leagues, table_height

page_header(
    "Soccer Story",
    "Top-5 European league analytics, club profiles, matchday tables, UCL predictions, transfer impact, and finances.",
)

matches = load("matches.csv")
ucl = load("ucl_prize_money.csv")
pts = load("points_by_matchday.csv")
fin = load("laliga_finances.csv")
transfers = load("transfer_totals.csv")
tv = load("tv_rights.csv")

latest_season = sorted(matches["season"].dropna().unique().tolist())[-1]
m_cur = matches[matches["season"] == latest_season].copy()
m_cur["date"] = pd.to_datetime(m_cur["date"])
latest_date_str = m_cur["date"].max().strftime("%b %d, %Y") if not m_cur.empty else "–"

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "League matches in dataset",
    f"{len(matches):,}",
    f"{pts.groupby(['league', 'season']).ngroups} seasons · through {latest_date_str}",
)
c2.metric(
    "UCL prize money seasons",
    f"{ucl.season.nunique()}",
    f"{ucl.season.min()} → {ucl.season.max()} + 2026-27 model",
)
c3.metric(
    "Transfer records",
    f"{len(transfers):,}",
    f"{transfers.competition.nunique()} leagues · 1992-93 → 2026-27",
)
c4.metric(
    "La Liga club accounts",
    f"{len(fin)} club-seasons",
    f"{fin.club.nunique()} clubs · TV rights {tv.season.min()} → {tv.season.max()}",
)

st.subheader("What's in the dashboard")
st.markdown(
    """
The sidebar has **7 pages**; each section page shows its sub-pages side by side as tabs:

- **🏟️ Club Profile**
  - **Club Summary**: club crest, current standing & form, table rivals (with deficit/lead gap), historical head-to-head rivals, accurate historical league titles (2-pt & 3-pt eras), 2026-27 UCL status, revenue/TV rights, transfer spend, and last 10 / last 6 home / last 6 away results.
  - **Head-to-Head**: all-time league head-to-head between any two clubs in the same league (last result, last home/away wins, biggest wins, win counts, last 10 games).
- **📅 League Table**
  - **League table by matchday**: Overall, Home, Away, and **8-game Form** tables for any matchday and any season in history.
  - **League table predictor**: edit remaining 2026-27 fixtures (with optional PPG projection) to simulate final standings and qualification/relegation zones.
  - **Mini-table calculator**: build custom head-to-head mini-tables among any group of clubs.
  - **Performance after matchday**: compare the best starts in history after any matchday (with optional 2-pts-per-win view).
  - **Most improved**: year-over-year points, PPG, GD, and position changes at the same matchday (including 2026-27 vs 2025-26) and full season-over-season turnarounds.
- **🏆 UCL**
  - **UCL Money**: club prize money history (2003-04 to 2024-25) plus a current-format earnings calculator.
  - **2026-27 UCL Prediction**: live league-phase standings and 10,000 Monte Carlo simulations for knockout odds, title chances, and expected prize money.
- **💸 Transfer Spending**
  - **Transfer Spending**: fees paid, received, and net spend across 15 leagues since 1992-93.
  - **Transfer Spending Impact**: regression and title-rate analysis linking 1-year and 3-year rolling spend to league points and titles.
- **💶 Finances**
  - **LaLiga Finances**: net profit margin, debt ratio, EBITDA/Debt, EBITDA/Interest, wages/revenue, and revenue mix from club annual accounts.
  - **TV Rights over time**: La Liga broadcast distributions (2008-09 to 2025-26) with club and season rundowns.
- **🎢 Analytics**
  - **Entertainment Index**: tunable 12-factor index (averaged over the last 12 matchdays) with league rankings, trends, and season-to-season comparison.
  - **Goals per game**: long-run scoring trends across Europe's top five leagues.
"""
)

st.subheader(f"{latest_season} league match coverage")
cov_rows = []
for lg in sort_leagues(matches["league"].dropna().unique().tolist()):
    sub = m_cur[m_cur["league"] == lg]
    if sub.empty:
        continue
    teams = sorted(set(sub["home"]) | set(sub["away"]))
    n_teams = len(teams)
    counts = pd.concat([sub["home"], sub["away"]]).value_counts()
    md_min, md_max = int(counts.min()), int(counts.max())
    md_label = f"MD {md_max}" if md_min == md_max else f"MD {md_min}–{md_max}"
    cov_rows.append({
        "League": lg,
        "Clubs": n_teams,
        "Matches played": len(sub),
        "Matchdays": md_label,
        "Latest match date": sub["date"].max().strftime("%Y-%m-%d"),
    })
cov_df = pd.DataFrame(cov_rows)
st.dataframe(cov_df, hide_index=True, use_container_width=True, height=table_height(len(cov_df)))

st.subheader("Data status")
status = pd.DataFrame([
    ["Top-5 league matches", "football-data.co.uk (1993-94 → today) + jalapic/engsoccerdata (older seasons)", f"ENG 1888-89, ESP 1928-29, ITA 1929-30, FRA 1932-33, GER 1963-64 → {latest_date_str}", "Real", "Top flights only; war years missing"],
    ["UCL prize money per club", "moneycoefficient.com (Internet Archive) to 2019-20; UEFA distribution reports from 2020-21", "2003-04 → 2024-25", "Real", "No component breakdown from 2020-21; 2025-26 missing"],
    ["UCL 2026-27 predictions", "UEFA public match & standings feed + Monte Carlo model", "League phase MD 1–6 results", "Real results, modelled future", "Model ignores injuries and squad changes"],
    ["Transfer spending", "Transfermarkt via footballdb pipeline (snapshot 25 Oct 2026)", "1992-93 → 2026-27, 15 leagues", "Real (snapshot)", "Not refreshed automatically"],
    ["La Liga club accounts", "Club annual accounts (PDF), hand-checked extraction", "2017-18 → 2025-26 (76 club-seasons)", "Real", "12 La Liga clubs; some figures from OCR"],
    ["TV rights", "LaLiga official broadcast distribution reports", "2008-09 → 2025-26", "Real", "La Liga & Segunda; other leagues not yet included"],
], columns=["Dataset", "Source", "Coverage", "Data", "Known gaps"])
st.dataframe(status, hide_index=True, use_container_width=True, height=table_height(len(status)))
