"""Build data/processed/fixtures_2026_27.csv from fixturedownload.com official 2026-27 calendars.

Usage:
    python scripts/build_fixtures_2026_27.py
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.club_names import build_team_matcher  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT_PATH = PROCESSED / "fixtures_2026_27.csv"

# La Liga first
FEEDS: list[tuple[str, str, int]] = [
    ("La Liga", "https://fixturedownload.com/feed/json/la-liga-2026", 380),
    ("Bundesliga", "https://fixturedownload.com/feed/json/bundesliga-2026", 306),
    ("Ligue 1", "https://fixturedownload.com/feed/json/ligue-1-2026", 306),
    ("Premier League", "https://fixturedownload.com/feed/json/epl-2026", 380),
    ("Serie A", "https://fixturedownload.com/feed/json/serie-a-2026", 380),
    ("Primeira Liga", "https://fixturedownload.com/feed/json/primeira-liga-2026", 306),
    ("Eredivisie", "https://fixturedownload.com/feed/json/eredivisie-2026", 306),
    ("Süper Lig", "https://fixturedownload.com/feed/json/super-lig-2026", 306),
    # Brasileirão Série A has no fixturedownload.com feed; pages fall back gracefully.
]

# Explicit per-league overrides only where club_names.build_team_matcher needs help
EXPLICIT_OVERRIDES: dict[str, dict[str, str]] = {
    "La Liga": {
        "R. Racing Club": "Racing Santander",
        "RC Deportivo": "Deportivo La Coruña",
        "RCD Espanyol de Barcelona": "Espanyol",
    },
    "Bundesliga": {
        "Borussia Mönchengladbach": "M'gladbach",
        "Borussia Monchengladbach": "M'gladbach",
        "Sport-Club Freiburg": "Freiburg",
    },
    "Ligue 1": {
        "Havre Athletic Club": "Le Havre",
    },
}

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def fetch_json(url: str) -> list[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build() -> pd.DataFrame:
    matches = pd.read_csv(PROCESSED / "matches.csv")
    m26 = matches[matches["season"] == "2026-27"]

    rows: list[dict] = []
    for league, url, expected_count in FEEDS:
        sub = m26[m26["league"] == league]
        canonical_teams = sorted(set(sub["home"]).union(sub["away"]))
        matcher = build_team_matcher(canonical_teams)
        overrides = EXPLICIT_OVERRIDES.get(league, {})

        raw = fetch_json(url)
        if len(raw) != expected_count:
            raise ValueError(f"{league}: expected {expected_count} fixtures, got {len(raw)}")

        unmatched: set[str] = set()
        for item in raw:
            h_raw = str(item["HomeTeam"]).strip()
            a_raw = str(item["AwayTeam"]).strip()
            h = overrides.get(h_raw) or matcher(h_raw)
            a = overrides.get(a_raw) or matcher(a_raw)
            if h is None:
                unmatched.add(h_raw)
            if a is None:
                unmatched.add(a_raw)
            date_utc = str(item.get("DateUtc", "")).strip()
            date_str = date_utc[:10] if len(date_utc) >= 10 else ""
            rows.append({
                "league": league,
                "season": "2026-27",
                "matchday": int(item["RoundNumber"]),
                "date": date_str,
                "home_team": h,
                "away_team": a,
                "source": "fixturedownload.com",
            })

        if unmatched:
            raise ValueError(f"{league}: unmatched team names: {sorted(unmatched)} (canonical: {canonical_teams})")

    df = pd.DataFrame(rows, columns=["league", "season", "matchday", "date", "home_team", "away_team", "source"])

    # Fix any feed typo where a return leg repeats (home, away) instead of (away, home)
    for league, _, _ in FEEDS:
        mask = df["league"] == league
        sub = df.loc[mask].sort_values(["matchday", "date"])
        seen: set[tuple[str, str]] = set()
        for idx, r in sub.iterrows():
            pair = (r["home_team"], r["away_team"])
            rev = (r["away_team"], r["home_team"])
            if pair in seen and rev not in seen:
                df.at[idx, "home_team"] = rev[0]
                df.at[idx, "away_team"] = rev[1]
                seen.add(rev)
            else:
                seen.add(pair)
    # Sort with La Liga first, then league, matchday, date, home_team
    rank = {lg: i for i, (lg, _, _) in enumerate(FEEDS)}
    df["_lg_key"] = df["league"].map(lambda x: (0 if x == "La Liga" else (2 if rank[x] > 4 else 1), rank[x] if rank[x] > 4 else 0, x))
    df = df.sort_values(["_lg_key", "matchday", "date", "home_team"]).drop(columns=["_lg_key"]).reset_index(drop=True)
    df.to_csv(OUT_PATH, index=False)
    return df


if __name__ == "__main__":
    df = build()
    print(f"Wrote {len(df)} fixtures to {OUT_PATH}")
    for lg, g in df.groupby("league", sort=False):
        print(f"  {lg}: {len(g)} fixtures, MD {g.matchday.min()}..{g.matchday.max()}, {g.home_team.nunique()} clubs")
