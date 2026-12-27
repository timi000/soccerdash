# ⚽ Soccer Story

A football data project with a **Streamlit dashboard** that answers these questions:

1. **🏆 Champions League money**: how much has each club earned from the UEFA Champions League, and what is a run in today's competition worth by league-phase position and stage reached?
2. **📈 Performance after matchday**: which teams have had the best starts in history, e.g. the most points after matchday 14?
3. **🔮 UCL 2026-27 predictions**: from the real league-phase results so far, how likely is each of the 36 clubs to make the top 8, the play-off, each knockout round and the title, and what prize money should it expect?
4. **💸 Transfer spending**: fees paid and received per club and league since 1992-93.
5. **💶 La Liga club finances**: which clubs have the best net profit margin, debt ratio, EBITDA/Debt, EBITDA/Interest, wages/revenue and revenue mix (TV, matchday, commercial)?

## Project layout

~~~
soccer-story/
├── app/                      # Streamlit dashboard
│   ├── streamlit_app.py      # entry point (navigation)
│   ├── home.py · ucl_money.py · ucl_predictions.py · points_after_matchday.py
│   ├── transfers.py · laliga_finances.py · tv_rights.py
│   └── utils.py
├── src/soccer_story/         # reusable scraping & processing code
│   ├── ucl.py                # UCL prize money (moneycoefficient + UEFA reports) + current-format calculator
│   ├── ucl_predict.py        # UEFA feed -> 2026-27 standings -> Monte Carlo predictions
│   ├── matchday.py           # results -> cumulative points per matchday, final tables
│   ├── finances.py           # La Liga accounts line items -> ratios
│   ├── league_tables.py      # worldfootball.net scraper (refactor of the notebook)
│   ├── transfers.py          # transfermarkt scraper (refactor of the notebook)
│   ├── db.py                 # optional Postgres export (uses DATABASE_URL)
│   └── http.py
├── scripts/build_data.py     # rebuilds everything in data/processed
├── scripts/build_tv_rights.py # TV rights: data/raw/tv_rights -> data/processed/tv_rights.csv
├── notebooks/                # original exploration notebooks (outputs cleared)
├── data/
│   ├── raw/                  # inputs (small ones committed, large ones git-ignored)
│   └── processed/            # CSVs the dashboard reads (committed)
├── tests/test_app.py         # smoke tests for every page
├── requirements.txt
└── .env.example
~~~

## Data sources

| Dataset | Source | Coverage | File |
|---|---|---|---|
| UCL prize money per club (with breakdown) | [moneycoefficient.com](https://www.moneycoefficient.com) season pages, read from the [Internet Archive](https://web.archive.org) because the live site no longer responds | 2003-04 → 2019-20 | `data/processed/ucl_prize_money.csv` |
| UCL prize money per club (totals) | UEFA's yearly distribution reports, as collected by the user's own `footballdb` pipeline (table `club_uefa_money`, backup of 25 Oct 2026, saved as `data/raw/ucl_uefa_reports/ucl_totals_uefa_reports.csv`). Stage reached from UEFA's public match feed (`match.uefa.com`). The report totals equal moneycoefficient's to the euro for 2003-04 → 2018-19; for 2019-20 the report total replaces the archived page, which was short of the final payments | 2020-21 → 2024-25 (+ 2019-20 correction) | same file, `source` column |
| UCL current-format amounts | [UEFA circular 13/2024](https://editorial.uefa.com/resources/028b-1a7880138a24-7a993e2e33d1-1000/20240322_circular_2024_13_en.pdf) (2024-27 cycle) | 2024-25 rates | `src/soccer_story/ucl.py` |
| UCL 2026-27 results, fixtures, standings | UEFA's public JSON feeds behind uefa.com (`match.uefa.com/v5/matches`, `standings.uefa.com/v1/standings`, seasonYear 2027) | League phase MD1-6 played (108 games, last on 9 Dec 2026), MD7-8 fixtures | `data/processed/ucl_2026_27_*.csv`, raw JSON in `data/raw/ucl_2026_27/` |
| Match results, 1993-94 → today | [football-data.co.uk](https://www.football-data.co.uk/data.php): La Liga, Premier League, Serie A, Bundesliga, Ligue 1, Eredivisie (N1), Primeira Liga (P1), Süper Lig (T1) and Brasileirão Série A (extra-league file `new/BRA.csv`). The current season is re-downloaded on every build | 1993-94 → current season (Primeira Liga and Süper Lig from 1994-95; Brasileirão from 2012) | `data/processed/matches.csv`, `points_by_matchday.csv`, `league_tables.csv` |
| Match results, older seasons | [jalapic/engsoccerdata](https://github.com/jalapic/engsoccerdata) (`data-raw/*.csv`), top flights only. Club names are mapped to football-data's spelling by matching the overlapping seasons. football-data wins wherever both cover a season | England 1888-89, Spain 1928-29, Italy 1929-30, France 1932-33, Germany (Bundesliga) 1963-64 → 1992-93 | same files, `source` column in `matches.csv` |
| Transfer spending | Transfermarkt league pages, collected by the user's `footballdb` pipeline (`club_transfer_totals`, backup of 25 Oct 2026) | 1992-93 → 2026-27, 15 leagues | `data/processed/transfer_totals.csv` |
| Club accounts | Clubs' published annual accounts (PDF). Line items were extracted with pdftotext or from an OCR cache, then checked by hand | 12 clubs, 2017-18 to 2024-25 where the PDFs allow (Barça to 2025-26) | `data/raw/club_financials/line_items.csv` → `data/processed/laliga_finances.csv` |
| Club TV money by season ("TV rights over time" page) | The user's own pipeline backup (table `club_tv_money`: the user's CSV, LaLiga, Premier League, Calcio e Finanza, fernsehgelder.de), plus LaLiga's published 2025-26 audiovisual distribution tables (Primera and Segunda), transcribed by hand. 2025-26 uses *Ingresos* after the Plan Impulso adjustments (income from the distribution; relegation compensation and obligaciones are kept in separate columns, not mixed in). Seasons are stored as start years (2024 = 2024-25). Legal 2025-26 club names are mapped to the historical names so each club is one series. Spain: 20 Primera clubs in 2008-09 to 2016-17 and 2019-20, 42 clubs incl. Segunda in 2017-18, 2018-19 and 2020-21 to 2025-26. Netherlands totals are identical every season (placeholder). Country-level TV estimates are not used | Spain 2008-09 → 2025-26; England, Italy, Germany 2008-09 → 2024-25; France 2008-09 → 2019-20; Netherlands 2013-14 → 2019-20 | `data/raw/tv_rights/*.csv` → `data/processed/tv_rights.csv` (`python scripts/build_tv_rights.py`) |

### UCL 2026-27 prediction model

Each club gets an Elo rating seeded from its UEFA club coefficient (1500 + 150 × z-score of log(coefficient + 5); debutants without a coefficient get the field's 25th percentile), then updated with every league-phase result so far (K = 30, goal-difference multiplier). Each remaining match is two Poisson goal counts, λ = 1.35 × exp(±0.9 × (rating gap + 60 home) / 400). The rest of the league phase is played 10,000 times; the table is sorted on points, goal difference, goals scored. Knockouts follow the 2024+ format: 9-24 play a two-legged play-off on the seeded pairs (9/10 v 23/24 …), the winners meet the top 8 on the fixed bracket, two legs up to the semi-finals and a one-off final. Level ties are settled by a weighted coin flip. Expected prize money averages `estimate_current_format()` over the simulations. Nothing is simulated for games already played; if the UEFA feed returns no results, the build stops instead of inventing them.

**Known gaps** (also flagged inside the app):
- UCL per-club money: 2020-21 → 2024-25 has totals only (no component split) and 2025-26 is not in the footballdb backup yet.
- The footballdb pipeline that produced those tables (`footballdb/*.py` in the original folder) only survives as compiled `__pycache__/*.pyc` files (Python 3.13); its outputs were taken from `backup/2026-10-25/`.
- Matchday history: top flights only; seasons cancelled during the World Wars are missing; Germany before the Bundesliga (1963) was regional and is not included; Spain's 1986-87 second phase is left out. The current season is only as fresh as football-data.co.uk's last upload (usually twice a week).
- Brasileirão Série A is a calendar-year league. Its seasons are stored under the YYYY-YY label that starts in the same year (2026 → 2026-27). fixturedownload.com has no Brasileirão feed, so it has no rows in `fixtures_2026_27.csv`. Eredivisie 2019-20 was abandoned without a champion. Club revenue data covers only the top-5 leagues.
- UCL predictions ignore injuries, transfers and domestic form; the play-off/R16 draw within each seeding pair is random.
- Transfer spending is a snapshot (Transfermarkt blocks scripted requests from the build machine).
- Finances coverage gaps (no accounts in the folder): Betis 2017-18, Celta 2021-22, Espanyol 2020-21 and 2021-22, Valencia before 2021-22, Villarreal 2019-20 to 2022-23, Zaragoza before 2020-21, Málaga before 2023-24. Athletic 2017-18 and 2018-19 come from a university thesis that reproduces the club accounts (finance costs and player-trading result blank). Betis 2018-19 to 2020-21 and Celta 2022-23 are consolidated group figures; FC Barcelona 2017-18 is the club-only P&L (no balance sheet, matchday/competitions not split). Restated prior-year columns are preferred over the original reports; the originals are in each row's notes.
- Finances for Real Sociedad (scanned summaries only), Levante (no statements in the 2024-25 file's text) and clubs whose accounts are not in the folder (Girona, Rayo, Osasuna, Mallorca, Getafe, Alavés...). OCR-derived rows are marked `extraction = ocr`; check them against the PDF.

### 2026-27 money so far and the value pillar

The "2026-27 money so far" tab on the UCL money page lists all 36 clubs with the fixed UEFA payments earned so far (participation fee + win/draw bonuses) and what each club would get if the league phase ended on the current table (ranking money, top-16 bonus, play-off fee, round-of-16 fee). A toggle switches the chart and table between the two views.

The **value pillar** is UEFA's 2024-27 replacement for the old market pool. It has a European part (country TV-market ranking combined with the 5-year coefficient ranking) and a non-European part (10-year coefficient ranking). Each part is split into 666 shares: European part = (37 - rank) x EUR 935k, non-European part = (37 - 10-year rank) x EUR 346k (UEFA circular 32/2025). The ranks come from the user's footballdb pipeline output `ucl_money` (backup of 25 Oct 2026), saved as `data/raw/ucl_uefa_reports/ucl_2026_27_value_pillar_footballdb.csv`. Its stored amounts equal these share values for all 36 clubs, and the total is EUR 853.1m. These are estimates of the season allocation: UEFA pays 75% in November and 25% in June, and a surplus can change the final figure. The value pillar does not depend on results.

## Run it locally

~~~bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
~~~

Rebuild the data (downloads match CSVs, re-parses UCL pages, recomputes ratios):

~~~bash
python scripts/build_data.py                 # everything
python scripts/build_data.py --only finances # just one step
python scripts/build_data.py --only ucl_predictions  # refresh the UCL table after each matchday
python -m pytest tests                       # smoke-test every dashboard page
~~~

To add or fix a club's finances, edit `data/raw/club_financials/line_items.csv` (EUR thousands) and run `--only finances`.

### Adding new club accounts (e.g. 2025-26)

1. Download the club's annual accounts PDF (usually on the club website under "información económica" / transparency).
2. Optional helper, for PDFs with a text layer:
   ~~~bash
   python scripts/extract_accounts.py ~/Downloads/betis_2025-26_accounts.pdf --club "Real Betis" --season 2025-26 --division Primera --prior
   ~~~
   It reads the PDF with `pdftotext` (scanned PDFs need `tesseract` with Spanish installed) and writes draft rows, flagged `extraction = auto_check`, to `data/raw/club_financials/line_items_auto_drafts.csv`. It does not change `line_items.csv`. The drafts are only a starting point: club layouts differ, so figures can be missing, picked from the wrong line, or in the wrong unit. Add `--dry-run` to only print the draft.
3. Open `data/raw/club_financials/line_items.csv` and add one row per club-season (EUR thousands). Columns: `club, season, division, revenue, matchday_rev, competitions_rev, tv_rev, commercial_rev, wages, d_and_a, operating_profit, finance_costs, net_profit, total_assets, non_current_liabilities, current_liabilities, borrowings_lt, borrowings_st, financial_debt, cash, player_trading_result, debt_note, source_file, extraction, notes`. Use the club name exactly as in existing rows. `financial_debt` = bank loans, bonds, stadium financing and LaLiga/CVC participative loans (long + short term), excluding transfer, staff and trade payables; leave it blank if the split cannot be established (the chart then falls back to total liabilities). `cash` = efectivo y otros activos liquidos equivalentes. `player_trading_result` = deterioro y resultado por enajenaciones del inmovilizado from the P&L. `matchday_rev` = ticketing + abonados y socios (+ stadium/VIP where reported); `competitions_rev` = ingresos por competiciones, plus UEFA money a club books under broadcasting if the accounts show it separately. Expenses are stored as positive numbers; results keep their sign.
4. Set `extraction` to `text` (or `ocr` if you read a scan) and note anything unusual in `notes`.
5. Rebuild and check:
   ~~~bash
   python scripts/build_data.py --only finances
   python -m pytest tests
   streamlit run app/streamlit_app.py
   ~~~
6. Commit `data/raw/club_financials/line_items.csv` and `data/processed/laliga_finances.csv` and push; Streamlit Community Cloud redeploys automatically.

## Deploy for free on Streamlit Community Cloud

1. Push this folder to a **public GitHub repo**:
   ~~~bash
   git init && git add . && git commit -m "Soccer Story dashboard"
   git branch -M main
   git remote add origin https://github.com/<you>/soccer-story.git
   git push -u origin main
   ~~~
2. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub and click **Create app**.
3. Pick the repo and branch `main`, and set **Main file path** to `app/streamlit_app.py`. Click **Deploy**.
4. Streamlit installs `requirements.txt` automatically. No secrets are needed. Every push to `main` redeploys the app.

## Optional: Postgres

The original notebooks wrote tables to a local Postgres database. Credentials now come from the environment: copy `.env.example` to `.env`, set `DATABASE_URL` and use `soccer_story.db.to_sql(df, "table")`. Never commit `.env`.

## Ratio definitions

- **Revenue** = *importe neto de la cifra de negocios* (net turnover, excludes player-sale profits)
- **Net profit margin** = net result / revenue
- **Debt ratio** = total liabilities / total assets (above 100% means negative equity)
- **EBITDA** = operating result + depreciation & amortisation. **EBITDA/Debt** uses *deudas a largo + corto plazo*. **EBITDA/Interest** uses *gastos financieros*
- **Wages/Revenue** = staff costs / revenue
- **TV share** = *retransmisión* / revenue
- **Matchday share** = (ticketing + *abonados y socios*, plus stadium/VIP/events where reported) / revenue. Competition money is not included.
- **Competitions (incl. UEFA) share** = *ingresos por competiciones* / revenue: UEFA and other competition distributions, domestic cups and friendlies. Clubs rarely split UEFA out on its own, so it is labelled "incl. UEFA". FC Barcelona books ticketing and hospitality inside its competitions line; for Barça those stay in matchday and only *amistosos y otros* counts as competitions. FC Barcelona books UEFA Champions League income inside TV rights; the accounts do not show that UEFA amount separately, so it stays in TV and is not moved. Villarreal books its UEFA market pool ('Competiciones Europeas (market pool)': €1.6m in 2024-25, €20.4m in 2023-24) under broadcasting; it is moved from TV into competitions. In 2017-18 and 2018-19 Villarreal booked UEFA income under competitions, so nothing is moved for those seasons. Villarreal's split comes from its LaLiga-format note, which adds up to slightly more than accounting turnover, so in the revenue-mix chart its parts are scaled down proportionally to 100% of revenue (before, 'Other' was negative and the bar was drawn backwards).
- **Commercial share** = (*comercialización + publicidad*) / revenue
- **Other** (revenue-mix chart) = revenue − TV − matchday − competitions − commercial, so the mix adds up to revenue
- `competitions_rev` in `line_items.csv` is filled for every club-season from the accounts (Espanyol's matchday, competitions and commercial lines were filled from its OCR note 16.7).

### Calculator: current format (UCL money page)

The calculator has a club selector with the 36 clubs of 2026-27 (default Real Betis) and a "No club / generic" option. Picking a club prefills wins, draws and league-phase position from its real results so far; they stay editable. The **Include value pillar** toggle (on by default) adds the club's estimated value pillar (European + non-European parts, same source as the 2026-27 money tab) to the total, the Breakdown chart and the position chart. With a club picked, a histogram shows that club's prize money across the saved 10,000 prediction simulations, with or without the value pillar depending on the toggle.
