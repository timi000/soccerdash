"""Build data/processed/cup_matches.csv from ESPN's public soccer scoreboard API.

Fetches verified 2025-26 and 2026-27 match results and scheduled fixtures for:
  - UEFA Champions League (uefa.champions)
  - Copa del Rey (esp.copa_del_rey)
  - FA Cup (eng.fa)
  - Coppa Italia (ita.coppa_italia)
  - DFB-Pokal (ger.dfb_pokal)
  - Coupe de France (fra.coupe_de_france)

Club names matching our European league clubs in matches.csv are
canonicalized via soccer_story.club_names; other opponents retain
their official ESPN display names.

Usage:
    python scripts/build_cup_matches.py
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
OUT_PATH = PROCESSED / "cup_matches.csv"

# La Liga / Spain first among domestic cups
COMPETITIONS: list[dict[str, str | None]] = [
    {"slug": "uefa.champions", "competition": "UEFA Champions League", "country": "Europe", "league": None},
    {"slug": "esp.copa_del_rey", "competition": "Copa del Rey", "country": "Spain", "league": "La Liga"},
    {"slug": "eng.fa", "competition": "FA Cup", "country": "England", "league": "Premier League"},
    {"slug": "ita.coppa_italia", "competition": "Coppa Italia", "country": "Italy", "league": "Serie A"},
    {"slug": "ger.dfb_pokal", "competition": "DFB-Pokal", "country": "Germany", "league": "Bundesliga"},
    {"slug": "fra.coupe_de_france", "competition": "Coupe de France", "country": "France", "league": "Ligue 1"},
]

CALENDAR_YEARS = (2025, 2026, 2027)
TARGET_SEASON_YEARS = {2025, 2026}

ROUND_LABELS: dict[str, str] = {
    "qualifying-round": "Qualifying Round",
    "preliminary-round": "Preliminary Round",
    "first-round": "First Round",
    "second-round": "Second Round",
    "third-round": "Third Round",
    "fourth-round": "Fourth Round",
    "fifth-round": "Fifth Round",
    "sixth-round": "Sixth Round",
    "seventh-round": "Seventh Round",
    "eighth-round": "Eighth Round",
    "round-of-64": "Round of 64",
    "round-of-32": "Round of 32",
    "round-of-16": "Round of 16",
    "league-phase": "League Phase",
    "knockout-round-playoffs": "Knockout Round Playoffs",
    "quarterfinals": "Quarterfinals",
    "semifinals": "Semifinals",
    "final": "Final",
}

# Explicit overrides for ESPN display names that differ from club_names aliases
EXPLICIT_OVERRIDES: dict[str, str] = {
    "AFC Bournemouth": "Bournemouth",
    "Brighton & Hove Albion": "Brighton",
    "Nottingham Forest": "Nott'm Forest",
    "Wolverhampton Wanderers": "Wolves",
    "Tottenham Hotspur": "Tottenham",
    "Manchester United": "Man United",
    "Manchester City": "Man City",
    "Newcastle United": "Newcastle",
    "West Ham United": "West Ham",
    "Leeds United": "Leeds",
    "Leicester City": "Leicester",
    "Ipswich Town": "Ipswich",
    "Sheffield United": "Sheffield United",
    "Sheffield Wednesday": "Sheffield Weds",
    "West Bromwich Albion": "West Brom",
    "Blackburn Rovers": "Blackburn",
    "Norwich City": "Norwich",
    "Coventry City": "Coventry",
    "Stoke City": "Stoke",
    "Swansea City": "Swansea",
    "Cardiff City": "Cardiff",
    "Hull City": "Hull",
    "Derby County": "Derby",
    "Luton Town": "Luton",
    "Birmingham City": "Birmingham",
    "Huddersfield Town": "Huddersfield",
    "Bolton Wanderers": "Bolton",
    "Charlton Athletic": "Charlton",
    "Wigan Athletic": "Wigan",
    "Queens Park Rangers": "QPR",
    "Atlético Madrid": "Atletico Madrid",
    "Athletic Club": "Athletic Club",
    "Real Betis": "Real Betis",
    "Real Sociedad": "Real Sociedad",
    "Celta Vigo": "Celta Vigo",
    "Deportivo Alavés": "Alaves",
    "Alavés": "Alaves",
    "Leganés": "Leganes",
    "Rayo Vallecano": "Rayo Vallecano",
    "RCD Espanyol": "Espanyol",
    "Espanyol": "Espanyol",
    "RCD Mallorca": "Mallorca",
    "CA Osasuna": "Osasuna",
    "UD Las Palmas": "Las Palmas",
    "Real Valladolid": "Real Valladolid",
    "Real Oviedo": "Real Oviedo",
    "Racing Santander": "Racing Santander",
    "Deportivo La Coruña": "Deportivo La Coruna",
    "Sporting Gijón": "Sporting Gijon",
    "Real Zaragoza": "Zaragoza",
    "Cádiz": "Cadiz",
    "Almería": "Almeria",
    "Málaga": "Malaga",
    "Córdoba": "Cordoba",
    "Bayern Munich": "Bayern Munich",
    "Bayer Leverkusen": "Leverkusen",
    "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "RB Leipzig": "RB Leipzig",
    "SC Freiburg": "Freiburg",
    "VfB Stuttgart": "Stuttgart",
    "VfL Wolfsburg": "Wolfsburg",
    "VfL Bochum": "Bochum",
    "TSG Hoffenheim": "Hoffenheim",
    "1. FC Union Berlin": "Union Berlin",
    "Union Berlin": "Union Berlin",
    "1. FSV Mainz 05": "Mainz",
    "Mainz": "Mainz",
    "FC Augsburg": "Augsburg",
    "Werder Bremen": "Werder Bremen",
    "1. FC Heidenheim 1846": "Heidenheim",
    "1. FC Heidenheim": "Heidenheim",
    "FC St. Pauli": "St Pauli",
    "St. Pauli": "St Pauli",
    "Holstein Kiel": "Holstein Kiel",
    "1. FC Köln": "FC Koln",
    "FC Cologne": "FC Koln",
    "Hamburger SV": "Hamburg",
    "Hertha Berlin": "Hertha",
    "Schalke 04": "Schalke 04",
    "1. FC Nürnberg": "Nurnberg",
    "1. FC Kaiserslautern": "Kaiserslautern",
    "Fortuna Düsseldorf": "Fortuna Dusseldorf",
    "Hannover 96": "Hannover",
    "SV Darmstadt 98": "Darmstadt",
    "Internazionale": "Inter",
    "Inter Milan": "Inter",
    "AC Milan": "Milan",
    "AS Roma": "Roma",
    "Hellas Verona": "Verona",
    "Paris Saint-Germain": "Paris SG",
    "Olympique de Marseille": "Marseille",
    "Marseille": "Marseille",
    "Olympique Lyonnais": "Lyon",
    "Lyon": "Lyon",
    "AS Monaco": "Monaco",
    "LOSC Lille": "Lille",
    "Lille": "Lille",
    "OGC Nice": "Nice",
    "RC Lens": "Lens",
    "Stade Rennais": "Rennes",
    "Rennes": "Rennes",
    "RC Strasbourg": "Strasbourg",
    "Strasbourg": "Strasbourg",
    "Stade Brestois 29": "Brest",
    "Brest": "Brest",
    "Stade de Reims": "Reims",
    "Reims": "Reims",
    "AS Saint-Étienne": "St Etienne",
    "Saint-Étienne": "St Etienne",
    "Le Havre AC": "Le Havre",
    "AJ Auxerre": "Auxerre",
    "Angers": "Angers",
    "Montpellier": "Montpellier",
    "FC Nantes": "Nantes",
    "Toulouse": "Toulouse",
    "Paris FC": "Paris FC",
    "FC Lorient": "Lorient",
    "FC Metz": "Metz",
}

# Lower-league / reserve / non-top-5 clubs that must NOT be fuzzy-matched to top-5 clubs
NEVER_MAP_EXACT: set[str] = {
    "Betis CF",
    "Real Madrid Castilla",
    "Barcelona Atlètic",
    "Atlético Baleares",
    "Atlético Astorga",
    "Atlético Antoniano",
    "Real Unión",
    "Real Avilés",
    "Real Jaén",
    "Real Ávila",
    "Unionistas de Salamanca",
    "Deportivo Minera",
    "Sporting Mahonés",
    "FC United of Manchester",
    "Salford City",
    "AFC Wimbledon",
    "Milton Keynes Dons",
    "Bristol City",
    "Bristol Rovers",
    "Cambridge United",
    "Carlisle United",
    "Colchester United",
    "Exeter City",
    "Lincoln City",
    "Mansfield Town",
    "Oxford United",
    "Peterborough United",
    "Plymouth Argyle",
    "Port Vale",
    "Preston North End",
    "Rotherham United",
    "Shrewsbury Town",
    "Stockport County",
    "Sunderland",  # Wait: Sunderland IS in Premier League historically/2025-26! Keep out of NEVER_MAP
}
NEVER_MAP_EXACT.discard("Sunderland")

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def fetch_espn_year(slug: str, year: int) -> list[dict]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={year}&limit=1000"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("events", [])


def season_label(year: int) -> str:
    return f"{year}-{str(year + 1)[-2:]}"


def format_round(slug: str | None) -> str:
    if not slug:
        return ""
    if slug in ROUND_LABELS:
        return ROUND_LABELS[slug]
    return slug.replace("-", " ").title()


def build_matchers(matches_df: pd.DataFrame) -> tuple[dict[str, object], object, set[str]]:
    """Build per-league and all-European-leagues canonical team matchers from matches.csv."""
    # Prefer recent canonical spellings (2015-16 onwards) first, then full history
    recent = matches_df[matches_df["season"] >= "2015-16"]
    per_league: dict[str, object] = {}
    all_teams: list[str] = []
    for lg in ["La Liga", "Premier League", "Serie A", "Bundesliga", "Ligue 1",
               "Primeira Liga", "Eredivisie", "Süper Lig"]:
        rec_sub = recent[recent["league"] == lg]
        all_sub = matches_df[matches_df["league"] == lg]
        rec_teams = sorted(set(rec_sub["home"]).union(rec_sub["away"]))
        hist_teams = sorted(set(all_sub["home"]).union(all_sub["away"]))
        ordered = list(dict.fromkeys(rec_teams + hist_teams))
        per_league[lg] = build_team_matcher(ordered)
        all_teams.extend(ordered)
    all_canonical = set(all_teams)
    all_matcher = build_team_matcher(all_teams)
    return per_league, all_matcher, all_canonical


def canonicalize_team(
    raw_name: str,
    league: str | None,
    per_league: dict[str, object],
    all_matcher: object,
    all_canonical: set[str],
) -> str:
    name = raw_name.strip()
    if not name or name in NEVER_MAP_EXACT:
        return name
    if name in EXPLICIT_OVERRIDES and EXPLICIT_OVERRIDES[name] in all_canonical:
        return EXPLICIT_OVERRIDES[name]
    matcher = per_league[league] if league else all_matcher
    matched = matcher(name)
    if matched:
        return matched
    return name


def build() -> pd.DataFrame:
    matches_df = pd.read_csv(PROCESSED / "matches.csv", usecols=["home", "away", "league", "season"])
    per_league, all_matcher, all_canonical = build_matchers(matches_df)

    rows: list[dict] = []
    mapped_log: dict[str, set[tuple[str, str]]] = {}

    for comp_cfg in COMPETITIONS:
        slug = str(comp_cfg["slug"])
        comp_name = str(comp_cfg["competition"])
        country = str(comp_cfg["country"])
        league = comp_cfg["league"]

        seen_ids: set[str] = set()
        mapped_log[comp_name] = set()

        for yr in CALENDAR_YEARS:
            events = fetch_espn_year(slug, yr)
            for ev in events:
                ev_id = str(ev.get("id", ""))
                if not ev_id or ev_id in seen_ids:
                    continue
                season_obj = ev.get("season", {}) or {}
                s_year = season_obj.get("year")
                if s_year not in TARGET_SEASON_YEARS:
                    continue
                seen_ids.add(ev_id)

                comps = ev.get("competitions", [])
                if not comps:
                    continue
                c0 = comps[0]
                competitors = c0.get("competitors", [])
                home_c = next((x for x in competitors if x.get("homeAway") == "home"), None)
                away_c = next((x for x in competitors if x.get("homeAway") == "away"), None)
                if not home_c or not away_c:
                    continue

                home_raw = str(home_c.get("team", {}).get("displayName", "")).strip()
                away_raw = str(away_c.get("team", {}).get("displayName", "")).strip()
                if not home_raw or not away_raw or home_raw.upper() == "TBD" or away_raw.upper() == "TBD":
                    continue

                home = canonicalize_team(home_raw, league, per_league, all_matcher, all_canonical)
                away = canonicalize_team(away_raw, league, per_league, all_matcher, all_canonical)
                if home != home_raw:
                    mapped_log[comp_name].add((home_raw, home))
                if away != away_raw:
                    mapped_log[comp_name].add((away_raw, away))

                status_type = (ev.get("status", {}) or {}).get("type", {}) or {}
                is_completed = bool(status_type.get("completed"))
                status_name = str(status_type.get("name", ""))
                # Skip postponed / cancelled matches without a result
                if status_name in {"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_CANCELLED"}:
                    continue

                if is_completed:
                    status = "completed"
                    try:
                        home_goals: int | None = int(home_c.get("score"))
                        away_goals: int | None = int(away_c.get("score"))
                    except (TypeError, ValueError):
                        status = "scheduled"
                        home_goals = None
                        away_goals = None
                else:
                    status = "scheduled"
                    home_goals = None
                    away_goals = None

                date_str = str(ev.get("date", ""))[:10]
                round_name = format_round(season_obj.get("slug"))

                rows.append(
                    {
                        "competition": comp_name,
                        "country": country,
                        "season": season_label(int(s_year)),
                        "date": date_str,
                        "round": round_name,
                        "home": home,
                        "away": away,
                        "home_goals": home_goals,
                        "away_goals": away_goals,
                        "status": status,
                        "source": f"espn:{slug}",
                    }
                )

    df = pd.DataFrame(rows)
    # Use nullable Int64 for goals so completed scores write as integers and scheduled as empty
    df["home_goals"] = df["home_goals"].astype("Int64")
    df["away_goals"] = df["away_goals"].astype("Int64")

    # Sort deterministically: competition order (UCL, Copa del Rey, ...), season desc, date desc
    comp_order = {str(c["competition"]): i for i, c in enumerate(COMPETITIONS)}
    df["_comp_ord"] = df["competition"].map(comp_order)
    df = df.sort_values(
        ["_comp_ord", "season", "date", "home", "away"],
        ascending=[True, False, False, True, True],
    ).drop(columns=["_comp_ord"]).reset_index(drop=True)

    df.to_csv(OUT_PATH, index=False)

    print(f"Wrote {len(df)} rows to {OUT_PATH}")
    print("\nCounts by competition & season & status:")
    print(df.groupby(["competition", "season", "status"], sort=False).size().to_string())

    print("\nSample name mappings (external -> canonical):")
    for comp_name, pairs in mapped_log.items():
        if pairs:
            sample = sorted(pairs)
            print(f"  {comp_name} ({len(sample)} mapped): {sample[:12]}")

    return df


if __name__ == "__main__":
    build()
