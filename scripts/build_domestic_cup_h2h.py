"""Build data/processed/domestic_cup_h2h.csv from ESPN's public soccer scoreboard API.

Pulls every completed domestic cup match ESPN returns (calendar years 2000-2027)
for the domestic cups of the 9 leagues covered by Soccerdash:

  - Copa del Rey        (esp.copa_del_rey)
  - FA Cup              (eng.fa)
  - EFL Cup             (eng.league_cup)
  - Coppa Italia        (ita.coppa_italia)
  - DFB-Pokal           (ger.dfb_pokal)
  - Coupe de France     (fra.coupe_de_france)
  - Taca de Portugal    (por.taca.portugal)
  - KNVB Beker          (ned.cup)
  - Copa do Brasil      (bra.copa_do_brazil)

The Turkish Cup is not offered by ESPN's soccer scoreboard API (every candidate
slug returns HTTP 400), so it is not included.

Only matches ESPN marks as completed with integer scores are kept. Scores are the
recorded score after extra time; a penalty shoot-out does not change the score.
Postponed, cancelled, abandoned and suspended matches are skipped. Raw responses
are cached under data/raw/espn_domestic_cups/ (git-ignored scratch) when
--cache is passed; otherwise everything is fetched live.

Club names are canonicalized to the matches.csv spellings of the cup's own
country (per-league matcher), with explicit overrides and a block-list of
look-alike lower-league clubs (e.g. "Betis CF" is not Real Betis).

Output columns match european_matches.csv:
    competition, season, date, round, home, away, home_goals, away_goals, source

Usage:
    python scripts/build_domestic_cup_h2h.py [--cache] [--offline]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.club_names import build_team_matcher  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT_PATH = PROCESSED / "domestic_cup_h2h.csv"
CACHE_DIR = ROOT / "data" / "raw" / "espn_domestic_cups"

# La Liga / Spain first.
COMPETITIONS: list[dict[str, str]] = [
    {"slug": "esp.copa_del_rey", "competition": "Copa del Rey", "league": "La Liga"},
    {"slug": "eng.fa", "competition": "FA Cup", "league": "Premier League"},
    {"slug": "eng.league_cup", "competition": "EFL Cup", "league": "Premier League"},
    {"slug": "ita.coppa_italia", "competition": "Coppa Italia", "league": "Serie A"},
    {"slug": "ger.dfb_pokal", "competition": "DFB-Pokal", "league": "Bundesliga"},
    {"slug": "fra.coupe_de_france", "competition": "Coupe de France", "league": "Ligue 1"},
    {"slug": "por.taca.portugal", "competition": "Taça de Portugal", "league": "Primeira Liga"},
    {"slug": "ned.cup", "competition": "KNVB Beker", "league": "Eredivisie"},
    {"slug": "bra.copa_do_brazil", "competition": "Copa do Brasil", "league": "Brasileirão Série A"},
]

CALENDAR_YEARS = range(2000, 2028)

# Calendar-year competitions (played within one calendar year).
CALENDAR_SEASON_COMPETITIONS = {"Copa do Brasil"}

ROUND_LABELS: dict[str, str] = {
    "qualifying-round": "Qualifying Round",
    "preliminary-round": "Preliminary Round",
    "first-round": "First Round",
    "1st-round": "First Round",
    "round-1": "First Round",
    "second-round": "Second Round",
    "2nd-round": "Second Round",
    "round-2": "Second Round",
    "third-round": "Third Round",
    "3rd-round": "Third Round",
    "round-3": "Third Round",
    "fourth-round": "Fourth Round",
    "4th-round": "Fourth Round",
    "fifth-round": "Fifth Round",
    "5th-round": "Fifth Round",
    "sixth-round": "Sixth Round",
    "seventh-round": "Seventh Round",
    "eighth-round": "Eighth Round",
    "ninth-round": "Ninth Round",
    "round-of-64": "Round of 64",
    "round-of-32": "Round of 32",
    "round-of-16": "Round of 16",
    "quarterfinals": "Quarterfinals",
    "quarter-finals": "Quarterfinals",
    "quarter-final": "Quarterfinals",
    "semifinals": "Semifinals",
    "semi-finals": "Semifinals",
    "semi-final": "Semifinals",
    "final": "Final",
    "finals": "Final",
    "round-4": "Fourth Round",
    "round-5": "Fifth Round",
    "round-6": "Sixth Round",
}

# ESPN display names -> canonical matches.csv names (league clubs).
EXPLICIT_OVERRIDES: dict[str, str] = {
    # England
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
    "Oldham Athletic": "Oldham",
    "Swindon Town": "Swindon",
    # Spain
    "Atlético Madrid": "Atletico Madrid",
    "Deportivo Alavés": "Alaves",
    "Alavés": "Alaves",
    "Leganés": "Leganes",
    "RCD Espanyol": "Espanyol",
    "RCD Mallorca": "Mallorca",
    "CA Osasuna": "Osasuna",
    "UD Las Palmas": "Las Palmas",
    "Deportivo": "Deportivo La Coruna",
    "Deportivo La Coruña": "Deportivo La Coruna",
    "Sporting Gijón": "Sporting Gijon",
    "Real Zaragoza": "Zaragoza",
    "Recreativo Huelva": "Recreativo",
    "Gimnàstic de Tarragona": "Gimnàstic",
    "Hercules": "Hércules",
    "Burgos": "Burgos CF",
    "Jaen": "Real Jaen",
    "Real Jaen CF": "Real Jaen",
    "UD Logroñés": "Logroñés",
    "Real Murcia": "Murcia",
    "Castellón": "CD Castellon",
    "Alcoyano": "CD Alcoyano",
    "Pontevedra": "Pontevedra CF",
    "SD Compostela": "Compostela",
    # Germany
    "Bayer Leverkusen": "Leverkusen",
    "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "SC Freiburg": "Freiburg",
    "VfB Stuttgart": "Stuttgart",
    "VfL Wolfsburg": "Wolfsburg",
    "VfL Bochum": "Bochum",
    "TSG Hoffenheim": "Hoffenheim",
    "Hoffenneim": "Hoffenheim",
    "1. FC Union Berlin": "Union Berlin",
    "1. FSV Mainz 05": "Mainz",
    "FC Augsburg": "Augsburg",
    "1. FC Heidenheim 1846": "Heidenheim",
    "FC St. Pauli": "St Pauli",
    "St. Pauli": "St Pauli",
    "1. FC Köln": "FC Koln",
    "FC Cologne": "FC Koln",
    "Hamburger SV": "Hamburg",
    "Hertha Berlin": "Hertha",
    "1. FC Nürnberg": "Nurnberg",
    "Fortuna Düsseldorf": "Fortuna Dusseldorf",
    "Hannover 96": "Hannover",
    "SV Darmstadt 98": "Darmstadt",
    "Alemannia Aachen": "Aachen",
    "Arminia Bielefeld": "Bielefeld",
    "Dynamo Dresden": "Dresden",
    "Energie Cottbus": "Cottbus",
    "MSV Duisburg": "Duisburg",
    "Karlsruher SC": "Karlsruhe",
    "KFC Uerdingen 05": "Uerdingen",
    "SG Wattenscheid 09": "Wattenscheid",
    "SSV Ulm 1846": "Ulm",
    "SV Waldhof Mannheim": "Waldhof Mannheim",
    "SpVgg Greuther Fürth": "Greuther Furth",
    "SpVgg Unterhaching": "Unterhaching",
    "TSV 1860 Munich": "Munich 1860",
    "TSV Eintracht Braunschweig": "Braunschweig",
    "Eintracht Braunschweig": "Braunschweig",
    "Saarbrücken": "1. FC Saarbrucken",
    "FC Saarbrucken": "1. FC Saarbrucken",
    "Wuppertaler": "Wuppertaler SV",
    # Italy
    "Internazionale": "Inter",
    "Inter Milan": "Inter",
    "AC Milan": "Milan",
    "AS Roma": "Roma",
    "Hellas Verona": "Verona",
    "Chievo Verona": "Chievo",
    "SPAL": "Spal",
    "Mantova": "AC Mantova",
    "Ternana": "Ternana Calcio",
    "Catanzaro": "US Catanzaro",
    # France
    "Paris Saint-Germain": "Paris SG",
    "Olympique de Marseille": "Marseille",
    "Olympique Lyonnais": "Lyon",
    "AS Monaco": "Monaco",
    "LOSC Lille": "Lille",
    "OGC Nice": "Nice",
    "RC Lens": "Lens",
    "Stade Rennais": "Rennes",
    "Stade Brestois 29": "Brest",
    "Stade de Reims": "Reims",
    "RC Strasbourg": "Strasbourg",
    "RC Strasbourg Alsace": "Strasbourg",
    "AS Saint-Étienne": "St Etienne",
    "Saint-Étienne": "St Etienne",
    "Le Havre AC": "Le Havre",
    "AJ Auxerre": "Auxerre",
    "FC Nantes": "Nantes",
    "FC Lorient": "Lorient",
    "FC Metz": "Metz",
    "AC Ajaccio": "Ajaccio",
    "GFC Ajaccio": "Ajaccio GFCO",
    "AS Nancy Lorraine": "Nancy",
    "SC Amiens": "Amiens",
    "Chamois Niortais FC": "Chamois Niortais",
    "FC Gueugnon": "Gueugnon",
    "FC Istres": "Istres",
    "Rouen": "FC Rouen",
    "Tours": "Tours FC",
    "Mulhouse": "FC Mulhouse",
    "Sete": "FC Sete",
    "SC Toulon": "Sporting Toulon Var",
    "Beziers AS": "AS Beziers",
    "Angouleme": "AS Angouleme",
    "Limoges": "Limoges FC",
    # Portugal
    "FC Porto": "Porto",
    "C.D. Nacional": "Nacional",
    "FC Famalicao": "Famalicão",
    "FC Penafiel": "Penafiel",
    "Leixoes": "Leixões",
    "Maritimo": "Marítimo",
    "SC Farense": "Farense",
    "Vitória de Guimaraes": "Vitória de Guimarães",
    "Académica de Coimbra": "Académica",
    "GD Chaves": "Chaves",
    "Uniao Leiria": "Leiria",
    "Vitoria Setubal": "Vitória de Setúbal",
    # Netherlands
    "Ajax Amsterdam": "Ajax",
    "Feyenoord Rotterdam": "Feyenoord",
    "FC Twente": "Twente",
    "FC Utrecht": "Utrecht",
    "FC Groningen": "Groningen",
    "FC Volendam": "Volendam",
    "FC Den Bosch": "Den Bosch",
    "FC Dordrecht": "Dordrecht",
    "Heracles Almelo": "Heracles",
    "PEC Zwolle": "PEC Zwolle",
    "Roda JC Kerkrade": "Roda JC",
    "SC Cambuur": "Cambuur",
    "VVV-Venlo": "VVV Venlo",
    "RBC Roosendaal": "Roosendaal",
    # Brazil
    "América (MG)": "América Mineiro",
    "Athletico-PR": "Athletico Paranaense",
    "Atlético-MG": "Atlético Mineiro",
    "Sport": "Sport Recife",
    "SC Santa Cruz": "Santa Cruz",
}

# Look-alike / regional / reserve clubs that must NOT be matched to a league club.
NEVER_MAP: set[str] = {
    # Spain
    "Betis CF",
    "Real Madrid Castilla",
    "Barcelona Atlètic",
    "Deportivo Murcia",  # not Real Murcia
    "Xerez Deportivo",  # Xerez Deportivo FC, not Xerez CD
    "SD Logroñés",  # distinct from the historic UD Logroñés ("Logroñés")
    "Mérida",  # Mérida AD (2013-), not the historic CP Mérida
    "Extremadura UD",  # distinct from CF Extremadura
    "CD Extremadura",
    "Condal  Club",
    "Andorra CF",
    # England
    "FC United of Manchester",
    "AFC Wimbledon",
    "Milton Keynes Dons",
    # France
    "CA Bastia",  # not SC Bastia
    "Bastia CA",
    "Bordeaux Stade",  # Stade Bordelais, not Girondins de Bordeaux
    "Stade Bordelais",
    "Amiens AC",  # not Amiens SC
    "Olympique Strasbourg",  # not RC Strasbourg
    # Germany
    "Werder Bremen II",
    "Bayern Munich II",
    "Hansa Rostock II",
    "Alemania Aachen II",
    "Bayer Leverkusen II",
    # Portugal
    "CF Benfica",  # not SL Benfica
    "Os Belenenses",  # the original club, distinct from Belenenses SAD ("Belenenses")
    "Felgueiras 1932",
    "Portimonense B",
    # Netherlands
    "SC Feyenoord",  # amateur club, not Feyenoord
    "Ajax Amateurs",
    "Jong Ajax",
    "Jong PSV",
    "Jong FC Twente",
    "Jong De Graafschap",
    "Amsterdam",
    # Brazil
    "Vasco da Gama AC",
    "Nacional FC",
    "Boavista",  # Boavista (RJ); handled per competition below
    "Athletic",  # Athletic Club (MG), not Athletic Club (Bilbao)
}

# "Boavista" is the Portuguese league club in Taça de Portugal but a different
# club (Boavista SC, Rio de Janeiro) in Copa do Brasil.
NEVER_MAP_BY_COMPETITION: dict[str, set[str]] = {
    "Copa do Brasil": {"Boavista", "Athletic", "Nacional FC", "Vasco da Gama AC", "Internacional de Limeira"},
}

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def fetch_espn_year(slug: str, year: int, cache: bool, offline: bool) -> list[dict]:
    path = CACHE_DIR / f"{slug}_{year}.json"
    if (cache or offline) and path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("events", [])
    if offline:
        return []
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={year}&limit=1000"
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=40) as resp:
                raw = resp.read()
            if cache:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            return json.loads(raw.decode("utf-8")).get("events", [])
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.0 + attempt)
    print(f"  WARNING: {slug} {year} failed: {last_err}")
    return []


def season_label(start_year: int) -> str:
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def format_round(slug: str | None) -> str:
    if not slug:
        return ""
    slug = str(slug)
    if slug in ROUND_LABELS:
        return ROUND_LABELS[slug]
    if slug.startswith("football-league-cup---"):
        tail = slug[len("football-league-cup---"):]
        return ROUND_LABELS.get(tail, tail.replace("-", " ").title())
    for prefix in ("coupe-de-france-", "german-dfb-pokal-", "spanish-copa-del-rey-", "coppa-italia-"):
        if slug.startswith(prefix) and slug[len(prefix):] in ROUND_LABELS:
            return ROUND_LABELS[slug[len(prefix):]]
    cleaned = slug
    for prefix in ("coupe-de-france-", "german-dfb-pokal-", "spanish-copa-del-rey-", "coppa-italia-"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    return cleaned.replace("-", " ").title()


def season_start_year(competition: str, espn_year: int | None, date_str: str) -> int | None:
    """Season start year.

    ESPN's season.year is the start year, except a few old entries (e.g. the
    2003-04 Copa del Rey final) where it is the end year. COVID-delayed finals
    played in July/August 2020 correctly keep ESPN's 2019.
    """
    if espn_year is None:
        return None
    espn_year = int(espn_year)
    if competition in CALENDAR_SEASON_COMPETITIONS:
        return espn_year
    try:
        y, m = int(date_str[:4]), int(date_str[5:7])
    except ValueError:
        return espn_year
    if espn_year == y and m < 7:
        return espn_year - 1
    return espn_year


def build_matchers(matches_df: pd.DataFrame) -> dict[str, tuple[object, set[str]]]:
    recent = matches_df[matches_df["season"] >= "2015-16"]
    out: dict[str, tuple[object, set[str]]] = {}
    for lg in matches_df["league"].dropna().unique():
        rec = recent[recent["league"] == lg]
        hist = matches_df[matches_df["league"] == lg]
        ordered = list(dict.fromkeys(
            sorted(set(rec["home"]) | set(rec["away"])) + sorted(set(hist["home"]) | set(hist["away"]))
        ))
        out[lg] = (build_team_matcher(ordered), set(ordered))
    return out


def canonicalize(raw: str, competition: str, league: str, matchers: dict[str, tuple[object, set[str]]]) -> str:
    name = raw.strip()
    matcher, canon = matchers[league]
    if not name:
        return name
    if name in NEVER_MAP_BY_COMPETITION.get(competition, set()):
        return name
    if name in NEVER_MAP and not (name == "Boavista" and competition == "Taça de Portugal"):
        return name
    override = EXPLICIT_OVERRIDES.get(name)
    if override and override in canon:
        return override
    if name in canon:
        return name
    hit = matcher(name)
    if hit and hit in canon:
        return hit
    return name


def _is_placeholder(name: str) -> bool:
    # "TBD", "TBD Home"... Unresolved "A/B" pairings only occur on postponed
    # (not completed) events, so a slash alone is not treated as a placeholder
    # ("Claira / St Laurent" is a real club).
    return (not name) or "TBD" in name.upper()


def build(cache: bool = False, offline: bool = False) -> pd.DataFrame:
    matches_df = pd.read_csv(PROCESSED / "matches.csv", usecols=["home", "away", "league", "season"])
    matchers = build_matchers(matches_df)

    jobs = [(c, y) for c in COMPETITIONS for y in CALENDAR_YEARS]

    def run(job):
        c, y = job
        return c["slug"], y, fetch_espn_year(c["slug"], y, cache, offline)

    with ThreadPoolExecutor(8) as ex:
        fetched = list(ex.map(run, jobs))
    events_by_slug: dict[str, list[dict]] = {}
    for slug, _y, evs in fetched:
        events_by_slug.setdefault(slug, []).extend(evs)

    rows: list[dict] = []
    mapped_log: dict[str, set[tuple[str, str]]] = {}
    skipped: dict[str, int] = {}
    for cfg in COMPETITIONS:
        slug, comp, league = cfg["slug"], cfg["competition"], cfg["league"]
        mapped_log[comp] = set()
        seen_ids: set[str] = set()
        for ev in events_by_slug.get(slug, []):
            ev_id = str(ev.get("id", ""))
            if not ev_id or ev_id in seen_ids:
                continue
            seen_ids.add(ev_id)
            status_type = (ev.get("status", {}) or {}).get("type", {}) or {}
            if not status_type.get("completed"):
                continue
            if str(status_type.get("name", "")) in {"STATUS_ABANDONED", "STATUS_SUSPENDED", "STATUS_POSTPONED", "STATUS_CANCELED"}:
                continue
            comps = ev.get("competitions") or []
            if not comps:
                continue
            competitors = comps[0].get("competitors", [])
            home_c = next((x for x in competitors if x.get("homeAway") == "home"), None)
            away_c = next((x for x in competitors if x.get("homeAway") == "away"), None)
            if not home_c or not away_c:
                continue
            home_raw = str((home_c.get("team") or {}).get("displayName", "")).strip()
            away_raw = str((away_c.get("team") or {}).get("displayName", "")).strip()
            if _is_placeholder(home_raw) or _is_placeholder(away_raw):
                skipped[comp] = skipped.get(comp, 0) + 1
                continue
            try:
                hg = int(str(home_c.get("score")).strip())
                ag = int(str(away_c.get("score")).strip())
            except (TypeError, ValueError):
                skipped[comp] = skipped.get(comp, 0) + 1
                continue
            if hg < 0 or ag < 0:
                continue
            date_str = str(ev.get("date", ""))[:10]
            if len(date_str) != 10:
                continue
            season_obj = ev.get("season", {}) or {}
            start = season_start_year(comp, season_obj.get("year"), date_str)
            if start is None:
                continue
            home = canonicalize(home_raw, comp, league, matchers)
            away = canonicalize(away_raw, comp, league, matchers)
            if home == away:
                skipped[comp] = skipped.get(comp, 0) + 1
                continue
            if home != home_raw:
                mapped_log[comp].add((home_raw, home))
            if away != away_raw:
                mapped_log[comp].add((away_raw, away))
            rows.append({
                "competition": comp,
                "season": season_label(start),
                "date": date_str,
                "round": format_round(season_obj.get("slug")),
                "home": home,
                "away": away,
                "home_goals": hg,
                "away_goals": ag,
                "source": f"ESPN scoreboard API ({slug})",
            })

    df = pd.DataFrame(rows, columns=[
        "competition", "season", "date", "round", "home", "away", "home_goals", "away_goals", "source",
    ])
    before = len(df)
    df = df.drop_duplicates(subset=["competition", "date", "home", "away"])
    # Same tie listed with home/away swapped on the same date.
    df = df.assign(_pair=df.apply(lambda r: "|".join(sorted([r["home"], r["away"]])), axis=1))
    df = df.drop_duplicates(subset=["competition", "date", "_pair"]).drop(columns="_pair")
    print(f"Dropped {before - len(df)} duplicate rows")

    order = {c["competition"]: i for i, c in enumerate(COMPETITIONS)}
    df["_o"] = df["competition"].map(order)
    df = df.sort_values(["_o", "date", "home", "away"], kind="stable").drop(columns="_o").reset_index(drop=True)
    df["home_goals"] = df["home_goals"].astype(int)
    df["away_goals"] = df["away_goals"].astype(int)
    df.to_csv(OUT_PATH, index=False)

    print(f"Wrote {len(df)} rows to {OUT_PATH}")
    print(df.groupby("competition", sort=False).agg(rows=("date", "size"), first=("season", "min"), last=("season", "max")).to_string())
    print("\nCompleted matches per competition and season:")
    print(df.groupby(["competition", "season"], sort=False).size().to_string())
    if skipped:
        print("\nSkipped (placeholder/invalid score):", skipped)
    print("\nName mappings (ESPN -> canonical):")
    for comp, pairs in mapped_log.items():
        print(f"  {comp} ({len(pairs)}): {sorted(pairs)}")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true", help="cache raw ESPN responses under data/raw/espn_domestic_cups")
    ap.add_argument("--offline", action="store_true", help="use cached responses only")
    args = ap.parse_args()
    build(cache=args.cache or args.offline, offline=args.offline)


if __name__ == "__main__":
    main()
