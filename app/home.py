import pandas as pd
import streamlit as st
from utils import load, page_header

page_header("Soccer Story", "Champions League money, historic league starts and La Liga club finances")

ucl, pts, fin = load("ucl_prize_money.csv"), load("points_by_matchday.csv"), load("laliga_finances.csv")
c1, c2, c3 = st.columns(3)
c1.metric("UCL seasons (club prize money)", f"{ucl.season.nunique()}", f"{ucl.season.min()} → {ucl.season.max()}")
c2.metric("League seasons with match data", f"{pts.groupby(['league', 'season']).ngroups}", f"5 leagues, {pts.season.min()} → today")
c3.metric("La Liga club-seasons with accounts", f"{len(fin)}", f"{fin.club.nunique()} clubs")

st.markdown(
    """
**Sections** (use the sidebar):

- **🏆 UCL money**: what each club earned in the Champions League (2003-04 to 2024-25) and a calculator
  for what a club can earn by league-phase position and stage reached in today's format.
- **🔮 UCL 2026-27 predictions**: the real league-phase table so far and 10,000 simulations of the rest of the
  competition: chances of the top 8, the play-off, each knockout round and the title, plus expected prize money.
- **📈 Performance after matchday**: the best starts in history after any matchday (e.g. MD 14), back to 1888-89 in
  England and the late 1920s in Spain and Italy, with an optional 2-points-for-a-win view.
- **💸 Transfer spending**: fees paid and received per club in 15 leagues since 1992-93.
- **💶 La Liga finances**: profit margin, debt ratio, EBITDA/Debt, EBITDA/Interest, wages/revenue and the
  revenue mix (TV, matchday, commercial) per club, from the clubs' own annual accounts.
"""
)

st.subheader("Data status")
status = pd.DataFrame([
    ["UCL prize money per club", "moneycoefficient.com (Internet Archive) to 2019-20; UEFA distribution reports (footballdb backup) from 2020-21", "2003-04 → 2024-25", "Real", "No component breakdown from 2020-21; 2025-26 missing"],
    ["Transfer spending", "Transfermarkt via your footballdb pipeline (backup 25 Oct 2026)", "1992-93 → 2026-27, 15 leagues", "Real (snapshot)", "Not refreshed automatically"],
    ["UCL calculator (current format)", "UEFA circular 13/2024 (2024-27 cycle)", "2024-25 rates", "Real (fixed amounts)", "Excludes the 'value pillar' (coefficient & market pool)"],
    ["UCL 2026-27 predictions", "UEFA public match & standings feed + Monte Carlo model", "League phase MD1-6 results", "Real results, modelled future", "Model ignores injuries and squad changes"],
    ["Matchday-by-matchday points", "football-data.co.uk (1993-94 →) + jalapic/engsoccerdata (older seasons)", "ENG 1888-89, ESP 1928-29, ITA 1929-30, FRA 1932-33, GER 1963-64 → today", "Real", "Top flights only; war years missing"],
    ["La Liga club accounts", "Club annual accounts (PDF), hand-checked extraction", "2023-24 → 2025-26", "Real", "12 clubs; some figures from OCR"],
], columns=["Dataset", "Source", "Coverage", "Data", "Known gaps"])
st.dataframe(status, hide_index=True, use_container_width=True)
