"""Build data/processed/club_revenues_europe.csv from Deloitte Football Money League tables.

Parses the verified annual Deloitte Football Money League rankings (EUR millions)
from Wikipedia's Deloitte_Football_Money_League article (sourced from Deloitte's
annual Football Money League reports, covering seasons 2004-05 through 2024-25),
filters to clubs in Europe's top 5 leagues (La Liga, Premier League, Serie A,
Bundesliga, Ligue 1), and canonicalizes club names to match matches.csv /
league_tables.csv.

Usage:
    python scripts/build_club_revenues.py
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from io import StringIO
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.club_names import build_team_matcher  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT_PATH = PROCESSED / "club_revenues_europe.csv"

WIKI_API_URL = (
    "https://en.wikipedia.org/w/api.php"
    "?action=parse&page=Deloitte_Football_Money_League&prop=text&format=json"
)
USER_AGENT = "SoccerdashBot/1.0 (https://github.com/soccerdash)"

# La Liga first
LEAGUE_ORDER = ["La Liga", "Premier League", "Serie A", "Bundesliga", "Ligue 1"]
COUNTRY_TO_LEAGUE = {
    "Spain": "La Liga",
    "England": "Premier League",
    "Italy": "Serie A",
    "Germany": "Bundesliga",
    "France": "Ligue 1",
}

# Earliest season with EUR million figures in Deloitte Money League tables
MIN_SEASON = "2004-05"


def fetch_wiki_html() -> str:
    req = urllib.request.Request(WIKI_API_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload["parse"]["text"]["*"]


def _clean_text(val: object) -> str:
    if pd.isna(val):
        return ""
    s = str(val)
    # Strip footnote markers like [16], [a], etc.
    s = re.sub(r"\[[^\]]*\]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_float(val: object) -> float | None:
    s = _clean_text(val).replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None
    return float(m.group(0))


def _parse_rank(val: object) -> int | None:
    s = _clean_text(val)
    m = re.match(r"^(\d+)", s)
    return int(m.group(1)) if m else None


def _flatten_cols(df: pd.DataFrame) -> list[str]:
    if isinstance(df.columns, pd.MultiIndex):
        out = []
        for tup in df.columns:
            parts = [str(p).strip() for p in tup if str(p).strip() and not str(p).startswith("Unnamed")]
            # Deduplicate consecutive identical parts
            dedup = []
            for p in parts:
                if not dedup or dedup[-1] != p:
                    dedup.append(p)
            out.append(" | ".join(dedup))
        return out
    return [str(c).strip() for c in df.columns]


def parse_season_tables(html: str) -> list[dict]:
    """Extract (season, rank, club_raw, revenue_eur_m, country, edition_year) rows."""
    # Split HTML by <h3> season headings like id="2024–25" or >2024–25<
    season_pattern = re.compile(
        r"<h3[^>]*>.*?(\d{4})[–-](\d{2}).*?</h3>",
        re.IGNORECASE | re.DOTALL,
    )
    matches = list(season_pattern.finditer(html))
    extracted: list[dict] = []

    for idx, m in enumerate(matches):
        start_year = int(m.group(1))
        end_yy = m.group(2)
        season = f"{start_year}-{end_yy}"
        if season < MIN_SEASON:
            continue
        edition_year = start_year + 2  # e.g. 2024-25 season -> 2026 edition

        seg_start = m.end()
        seg_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(html)
        # Stop before any <h2> section after Rankings by season
        h2_pos = html.find("<h2", seg_start, seg_end)
        if h2_pos != -1:
            seg_end = h2_pos
        segment = html[seg_start:seg_end]

        try:
            tables = pd.read_html(StringIO(segment))
        except ValueError:
            continue

        # Find the club ranking table (has Club and Revenue (€ million))
        target = None
        for tbl in tables:
            cols = _flatten_cols(tbl)
            cols_lower = [c.lower() for c in cols]
            has_club = any("club" in c for c in cols_lower)
            has_eur = any("revenue" in c and ("€" in c or "eur" in c) for c in cols_lower)
            if has_club and has_eur:
                tbl.columns = cols
                target = tbl
                break
        if target is None:
            continue

        cols = list(target.columns)
        club_col = next(c for c in cols if "club" in c.lower())
        rank_col = next((c for c in cols if "rank" in c.lower()), cols[0])
        country_col = next((c for c in cols if "country" in c.lower()), None)
        # Prefer Total revenue column when breakdown columns exist
        rev_col = next(
            (c for c in cols if "revenue" in c.lower() and "total" in c.lower()),
            next(c for c in cols if "revenue" in c.lower() and ("€" in c or "eur" in c.lower())),
        )

        for _, row in target.iterrows():
            club_raw = _clean_text(row[club_col])
            if not club_raw or club_raw.lower() in {"club", "total"}:
                continue
            rev = _parse_float(row[rev_col])
            if rev is None or rev <= 0:
                continue
            rank = _parse_rank(row[rank_col])
            country = _clean_text(row[country_col]) if country_col else ""
            extracted.append(
                {
                    "season": season,
                    "edition_year": edition_year,
                    "rank": rank,
                    "club_raw": club_raw,
                    "revenue_eur_m": round(rev, 1),
                    "country": country,
                }
            )
    return extracted


def build() -> pd.DataFrame:
    tables_df = pd.read_csv(PROCESSED / "league_tables.csv", usecols=["league", "season", "team"])
    # Build per-(league, season) matchers AND per-league historical fallback matchers
    season_matchers: dict[tuple[str, str], object] = {}
    for (lg, seas), grp in tables_df.groupby(["league", "season"], sort=False):
        season_matchers[(lg, seas)] = build_team_matcher(grp["team"].unique())

    league_matchers: dict[str, object] = {}
    for lg in LEAGUE_ORDER:
        sub = tables_df[tables_df["league"] == lg]
        # Prefer recent canonical spellings first
        rec = sorted(set(sub[sub["season"] >= "2015-16"]["team"]))
        all_t = sorted(set(sub["team"]))
        league_matchers[lg] = build_team_matcher(list(dict.fromkeys(rec + all_t)))

    html = fetch_wiki_html()
    raw_rows = parse_season_tables(html)

    out_rows: list[dict] = []
    unmatched_top5: list[tuple[str, str, str]] = []

    for item in raw_rows:
        country = item["country"]
        league = COUNTRY_TO_LEAGUE.get(country)
        if not league:
            # Exclude non-top-5-league clubs (e.g., Portugal, Brazil, Netherlands, Russia, Turkey, Scotland)
            continue

        season = item["season"]
        club_raw = item["club_raw"]

        # Match against that exact league-season first, then league history (for relegated clubs in Money League)
        canon = None
        sm = season_matchers.get((league, season))
        if sm is not None:
            canon = sm(club_raw)
        if canon is None:
            canon = league_matchers[league](club_raw)
        if canon is None:
            unmatched_top5.append((season, league, club_raw))
            continue

        rank_str = f"Rank #{item['rank']}" if item["rank"] is not None else "Ranked"
        out_rows.append(
            {
                "season": season,
                "league": league,
                "club": canon,
                "revenue_eur_m": item["revenue_eur_m"],
                "source": f"Deloitte Football Money League {item['edition_year']}",
                "notes": f"{rank_str} in Deloitte Football Money League {item['edition_year']} (via Wikipedia)",
            }
        )

    df = pd.DataFrame(out_rows)
    # Deduplicate if any season had duplicate entries
    df = df.drop_duplicates(subset=["season", "league", "club"], keep="first")

    lg_ord = {lg: i for i, lg in enumerate(LEAGUE_ORDER)}
    df["_lg_ord"] = df["league"].map(lg_ord)
    df = (
        df.sort_values(["season", "_lg_ord", "revenue_eur_m"], ascending=[False, True, False])
        .drop(columns=["_lg_ord"])
        .reset_index(drop=True)
    )

    df.to_csv(OUT_PATH, index=False)
    print(f"Wrote {len(df)} rows to {OUT_PATH}")
    print(f"Seasons covered: {df['season'].min()} .. {df['season'].max()} ({df['season'].nunique()} seasons)")
    print("\nRows by league:")
    print(df.groupby("league", sort=False).size().reindex(LEAGUE_ORDER).to_string())
    print("\nLatest 2 seasons counts by league:")
    recent = df[df["season"].isin(["2024-25", "2023-24"])]
    print(recent.groupby(["season", "league"]).size().unstack(fill_value=0)[LEAGUE_ORDER].to_string())
    if unmatched_top5:
        print(f"\nWARNING unmatched top-5 clubs ({len(unmatched_top5)}): {unmatched_top5[:20]}")
    return df


if __name__ == "__main__":
    build()
