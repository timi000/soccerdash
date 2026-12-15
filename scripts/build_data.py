"""Rebuild every processed dataset used by the dashboard.

    python scripts/build_data.py            # all
    python scripts/build_data.py --only ucl matchday finances
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from soccer_story import DATA_PROCESSED, DATA_RAW, finances, matchday, ucl, ucl_predict  # noqa: E402


def build_ucl() -> None:
    hist = ucl.build_history(DATA_RAW / "ucl_moneycoefficient")
    reports = DATA_RAW / "ucl_uefa_reports"
    if (reports / ucl.REPORTS_FILE).exists():
        hist = ucl.fix_2019_20(hist, reports)
        hist = pd.concat([hist, ucl.build_recent(reports, hist)], ignore_index=True)
    hist.to_csv(DATA_PROCESSED / "ucl_prize_money.csv", index=False)
    print(f"ucl_prize_money.csv: {len(hist)} rows, {hist.season.nunique()} seasons")


def build_matchday() -> None:
    raw = DATA_RAW / "football_data"
    matchday.download(raw)
    recent = matchday.load_matches(raw)
    hist_dir = DATA_RAW / "engsoccerdata"
    matchday.download_history(hist_dir)
    m = matchday.merge_history(recent, matchday.load_history(hist_dir))
    pts = matchday.cumulative_points(m)
    pts.drop(columns=["date"]).to_csv(DATA_PROCESSED / "points_by_matchday.csv", index=False)
    m.to_csv(DATA_PROCESSED / "matches.csv", index=False)
    matchday.final_tables(pts).to_csv(DATA_PROCESSED / "league_tables.csv", index=False)
    print(f"matches.csv: {len(m)} matches; points_by_matchday.csv: {len(pts)} rows")
    print(matchday.coverage(m).to_string(index=False))


def build_finances() -> None:
    items = pd.read_csv(DATA_RAW / "club_financials" / "line_items.csv")
    out = finances.compute_ratios(items)
    out.to_csv(DATA_PROCESSED / "laliga_finances.csv", index=False)
    print(f"laliga_finances.csv: {len(out)} club-seasons")


def build_ucl_predictions(n: int = 10_000) -> None:
    """Real 2026-27 league-phase results from UEFA's feed -> Monte Carlo predictions (cached CSVs)."""
    matches, teams = ucl_predict.fetch(DATA_RAW / "ucl_2026_27")
    played = matches[matches.status == "FINISHED"]
    if played.empty:
        raise SystemExit("No real UCL results available: predictions not built.")
    pred, sims = ucl_predict.simulate(matches, teams, n=n, return_money=True)
    sims.round(0).astype("int64").to_csv(DATA_PROCESSED / "ucl_2026_27_prize_sims.csv.gz", index=False)
    pred["as_of_utc"] = played.kickoff_utc.max()
    matches.to_csv(DATA_PROCESSED / "ucl_2026_27_matches.csv", index=False)
    teams.to_csv(DATA_PROCESSED / "ucl_2026_27_standings.csv", index=False)
    pred.to_csv(DATA_PROCESSED / "ucl_2026_27_predictions.csv", index=False)
    print(f"ucl_2026_27_predictions.csv: {len(pred)} clubs, {len(played)} results to {played.kickoff_utc.max()}, {n} sims")


STEPS = {"ucl": build_ucl, "matchday": build_matchday, "finances": build_finances,
         "ucl_predictions": build_ucl_predictions}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=list(STEPS), default=list(STEPS))
    args = ap.parse_args()
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    for name in args.only:
        STEPS[name]()
