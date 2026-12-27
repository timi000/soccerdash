#!/usr/bin/env python3
"""Build data/processed/european_matches.csv for Head-to-Head.

Verified public sources (completed matches with integer scores only):

* UEFA Champions League (incl. European Cup), 1955-56 to 2015-16:
  jalapic/engsoccerdata ``data-raw/champs.csv`` (scores after extra time:
  ``tothgoal``/``totvgoal``). The file's two later rows (2016 and 2017 finals)
  are not used; ESPN covers those seasons.
* UEFA Champions League, 2016-17 to 2026-27:
  ESPN public scoreboard API, slug ``uefa.champions``.
* UEFA Europa League (UEFA Cup), 1971-72 to 2008-09:
  English Wikipedia UEFA Cup season pages and their round subpages.
  The Inter-Cities Fairs Cup (1955-1971) is not included.
* UEFA Europa League, 2009-10 to 2026-27:
  ESPN public scoreboard API, slug ``uefa.europa``.
* UEFA Conference League, 2021-22 to 2026-27:
  ESPN public scoreboard API, slug ``uefa.europa.conf``.

ESPN scores that differ from the official awarded result, and finished matches
ESPN marks suspended/abandoned, are corrected from RSSSF season pages
(https://www.rsssf.org/ec/) and cross-checked against the 11footy dataset
(fm-devlab/11footy-dataset). See SCORE_CORRECTIONS and SUPPLEMENTAL_MATCHES.

Usage:
    python scripts/build_european_matches.py [--offline] [--refresh]

Downloads are cached in ``$EUROPEAN_MATCHES_CACHE`` or
``/tmp/european_matches_cache``. ``--offline`` uses the cache only.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soccer_story.club_names import build_team_matcher  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
OUT = PROCESSED / "european_matches.csv"
CACHE = Path(os.environ.get("EUROPEAN_MATCHES_CACHE", "/tmp/european_matches_cache"))
SCRATCH = Path("/workspace/euro-h2h")  # research cache from development, reused if present

USER_AGENT = "Mozilla/5.0 (compatible; soccerdash-research/1.0)"

UCL = "UEFA Champions League"
UEL = "UEFA Europa League"
UECL = "UEFA Conference League"

SRC_CHAMPS = "engsoccerdata champs.csv (jalapic/engsoccerdata)"
SRC_ESPN = "ESPN scoreboard API ({slug})"
SRC_WIKI = "Wikipedia UEFA Cup season pages"
SRC_RSSSF = "ESPN scoreboard API (uefa.europa); official result from RSSSF"

COLUMNS = [
    "competition",
    "season",
    "date",
    "round",
    "home",
    "away",
    "home_goals",
    "away_goals",
    "source",
]

ESPN_DONE = {
    "STATUS_FULL_TIME",
    "STATUS_FINAL",
    "STATUS_FINAL_AET",
    "STATUS_FINAL_PEN",
    "STATUS_FINAL_AGT",
}

# Official results where ESPN stores the on-pitch score of a match later awarded,
# or a wrong score. Verified on RSSSF season pages.
# key: (competition, date, espn_home, espn_away) -> (home_goals, away_goals)
SCORE_CORRECTIONS: dict[tuple[str, str, str, str], tuple[int, int]] = {
    # RSSSF 2010-11: "1st leg awarded 0-3, originally 2-1"
    (UEL, "2010-07-15", "FK Baku", "Buducnost Podgorica"): (0, 3),
    # RSSSF 2011-12: Sion disqualified; both matches awarded 0-3 against Sion
    (UEL, "2011-08-18", "Celtic", "FC Sion"): (3, 0),
    (UEL, "2011-08-25", "FC Sion", "Celtic"): (0, 3),
    # RSSSF 2012-13 lists FK Sarajevo 5-2 Hibernians; 11footy agrees
    (UEL, "2012-07-05", "FK Sarajevo", "Hibernians"): (5, 2),
    # RSSSF 2012-13: EB/Streymur 3-1, 0-2 Gandzasar (second leg Gandzasar 2-0)
    (UEL, "2012-07-12", "Gandzasar Kapan", "EB Streymur"): (2, 0),
    # RSSSF 2012-13: "1st leg awarded 0-3, originally 3-0"
    (UEL, "2012-08-02", "Arsenal Kyiv", "Mura"): (0, 3),
}

# Finished matches ESPN marks as not completed. Scores from RSSSF / Wikipedia.
SUPPLEMENTAL_MATCHES: list[dict] = [
    # RSSSF 2009-10: "1st leg abandoned at 0-2 in 87', awarded 0-3"
    dict(competition=UEL, season="2009-10", date="2009-08-20", round="Play-off Round",
         home="Dinamo Bucuresti", away="Liberec", home_goals=0, away_goals=3, source=SRC_RSSSF),
    # RSSSF 2012-13: Dila Gori 0-1 Anorthosis, 2nd leg awarded 0-3 (Anorthosis 0-3 Dila Gori)
    dict(competition=UEL, season="2012-13", date="2012-08-09", round="Third Qualifying Round",
         home="Anorthosis", away="Dila Gori", home_goals=0, away_goals=3, source=SRC_RSSSF),
    # Wikipedia 2014-15 UEFA Europa League qualifying (play-off round): 1-0 and 3-0
    dict(competition=UEL, season="2014-15", date="2014-08-21", round="Play-off Round",
         home="Real Sociedad", away="Krasnodar", home_goals=1, away_goals=0, source=SRC_RSSSF),
    dict(competition=UEL, season="2014-15", date="2014-08-28", round="Play-off Round",
         home="Krasnodar", away="Real Sociedad", home_goals=3, away_goals=0, source=SRC_RSSSF),
]

CHAMPS_ROUNDS = {
    "prelim": "Preliminary Round",
    "Q-1": "First Qualifying Round",
    "Q-2": "Second Qualifying Round",
    "Q-3": "Third Qualifying Round",
    "Q-PO": "Play-off Round",
    "Round1": "First Round",
    "Round2": "Second Round",
    "1": "First Round",
    "R16": "Round of 16",
    "QF": "Quarter-finals",
    "SF": "Semi-finals",
    "final": "Final",
    "PrelimF": "Preliminary Final",
}


def season_label(start_year: int) -> str:
    return f"{start_year}-{str(start_year + 1)[-2:]}"


def champs_round(value) -> str:
    if not isinstance(value, str):
        return ""
    if value in CHAMPS_ROUNDS:
        return CHAMPS_ROUNDS[value]
    m = re.match(r"Group([A-H])(?:-(prelim|inter))?$", value)
    if m:
        base = f"Group {m.group(1)}"
        if m.group(2) == "prelim":
            return f"First {base.replace('Group', 'Group Stage, Group')}"
        if m.group(2) == "inter":
            return f"Second Group Stage, Group {m.group(1)}"
        return f"Group Stage, {base}"
    return value


def espn_round(slug: str | None) -> str:
    if not slug:
        return ""
    s = re.sub(r"^\d{4}(?:\d{2,4})?-", "", slug)
    labels = {
        "first-round": "First Round",
        "second-round": "Second Round",
        "third-round": "Third Round",
        "preliminary-round": "Preliminary Round",
        "qualifying-round": "Qualifying Round",
        "qualifying-first-round": "First Qualifying Round",
        "qualifying-second-round": "Second Qualifying Round",
        "qualifying-third-round": "Third Qualifying Round",
        "first-qualifying-round": "First Qualifying Round",
        "second-qualifying-round": "Second Qualifying Round",
        "third-qualifying-round": "Third Qualifying Round",
        "playoff-round": "Play-off Round",
        "play-off-round": "Play-off Round",
        "playoff": "Play-off Round",
        "playoffs": "Play-off Round",
        "group-stage": "Group Stage",
        "second-phase": "Second Group Stage",
        "league-phase": "League Phase",
        "knockout-round-playoffs": "Knockout Round Play-offs",
        "round-of-32": "Round of 32",
        "round-of-16": "Round of 16",
        "quarterfinals": "Quarter-finals",
        "quarter-finals": "Quarter-finals",
        "semifinals": "Semi-finals",
        "semi-finals": "Semi-finals",
        "final": "Final",
    }
    return labels.get(s, s.replace("-", " ").title())


# ---------------------------------------------------------------------------
# Downloading / cache
# ---------------------------------------------------------------------------

def _download(url: str, dest: Path, refresh: bool, offline: bool, scratch: Path | None = None) -> bytes:
    if dest.exists() and not refresh:
        return dest.read_bytes()
    if scratch is not None and scratch.exists() and not refresh:
        data = scratch.read_bytes()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return data
    if offline:
        raise FileNotFoundError(f"offline and not cached: {url}")
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            time.sleep(0.15)
            return data
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"failed to download {url}: {last_err}")


def load_champs(refresh: bool, offline: bool) -> pd.DataFrame:
    url = "https://raw.githubusercontent.com/jalapic/engsoccerdata/master/data-raw/champs.csv"
    data = _download(url, CACHE / "champs.csv", refresh, offline, SCRATCH / "esd" / "data-raw" / "champs.csv")
    from io import BytesIO

    return pd.read_csv(BytesIO(data))


def load_espn(slug: str, year: int, refresh: bool, offline: bool) -> list[dict]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={year}&limit=1000"
    data = _download(url, CACHE / "espn" / f"{slug}_{year}.json", refresh, offline, SCRATCH / "espn" / f"{slug}_{year}.json")
    return json.loads(data.decode("utf-8")).get("events", [])


def _wiki_fetch(title: str, refresh: bool, offline: bool) -> str:
    url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title)
    safe = title.replace("/", "_")
    data = _download(url, CACHE / "wiki" / f"{safe}.html", refresh, offline, SCRATCH / "wp" / f"{safe}.html")
    return data.decode("utf-8")


def wiki_season_pages(start_year: int, refresh: bool, offline: bool) -> list[tuple[str, str]]:
    """Return (page title, html) for a UEFA Cup season, following round subpages."""
    base = f"{start_year}–{str(start_year + 1)[-2:]}_UEFA_Cup"
    pages = [(base, _wiki_fetch(base, refresh, offline))]
    hrefs = set()
    for _, t in pages:
        for h in re.findall(r'href="(?:https://en\.wikipedia\.org)?/wiki/([^"]+)"', t):
            hrefs.add(urllib.parse.unquote(h).split("#")[0])
    # 1999-2000 subpages use the full year in the title.
    alt = f"{start_year}–{start_year + 1}_UEFA_Cup"
    subs = sorted(
        h for h in hrefs
        if (h.startswith(base + "_") or h.startswith(alt + "_")) and "Winners" not in h and ":" not in h
    )
    for s in subs:
        pages.append((s, _wiki_fetch(s, refresh, offline)))
    return pages


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_champs(df: pd.DataFrame) -> list[dict]:
    rows = []
    df = df[df["Season"] <= 2015]
    for r in df.itertuples(index=False):
        rows.append(
            dict(
                competition=UCL,
                season=season_label(int(r.Season)),
                date=str(r.Date)[:10],
                round=champs_round(r.round),
                home=str(r.home).strip(),
                away=str(r.visitor).strip(),
                home_goals=int(r.tothgoal),
                away_goals=int(r.totvgoal),
                source=SRC_CHAMPS,
                home_country=str(r.hcountry),
                away_country=str(r.vcountry),
            )
        )
    return rows


def parse_espn(slug: str, competition: str, min_season: int, refresh: bool, offline: bool) -> list[dict]:
    rows = []
    seen: set[str] = set()
    corrections_used = set()
    # Since 2020 ESPN serves qualifying matches under a separate ``<slug>_qual``
    # scoreboard; earlier seasons carry them in the main slug. Merge both by id.
    for year in range(2001, 2028):
      for feed in (slug, slug + "_qual"):
        for e in load_espn(feed, year, refresh, offline):
                if e["id"] in seen:
                    continue
                seen.add(e["id"])
                status = e["status"]["type"]
                if status.get("name") not in ESPN_DONE or not status.get("completed"):
                    continue
                season_year = int(e.get("season", {}).get("year"))
                if season_year < min_season or season_year > 2026:
                    continue
                comp = {c["homeAway"]: c for c in e["competitions"][0]["competitors"]}
                if "home" not in comp or "away" not in comp:
                    continue
                home = comp["home"]["team"]["displayName"].strip()
                away = comp["away"]["team"]["displayName"].strip()
                home_id = str(comp["home"]["team"].get("id", ""))
                away_id = str(comp["away"]["team"].get("id", ""))
                try:
                    hg = int(comp["home"]["score"])
                    ag = int(comp["away"]["score"])
                except (KeyError, TypeError, ValueError):
                    continue
                date = e["date"][:10]
                source = SRC_ESPN.format(slug=slug)
                key = (competition, date, home, away)
                if key in SCORE_CORRECTIONS:
                    hg, ag = SCORE_CORRECTIONS[key]
                    corrections_used.add(key)
                    source = source + "; official result from RSSSF"
                rows.append(
                    dict(
                        competition=competition,
                        season=season_label(season_year),
                        date=date,
                        round=espn_round(e.get("season", {}).get("slug")),
                        home=home,
                        away=away,
                        home_goals=hg,
                        away_goals=ag,
                        source=source,
                        home_country="",
                        away_country="",
                        home_id=home_id,
                        away_id=away_id,
                    )
                )
    missing = [k for k in SCORE_CORRECTIONS if k[0] == competition and k not in corrections_used]
    if missing:
        print(f"WARNING: score corrections not matched for {competition}: {missing}", file=sys.stderr)
    return rows


def _clean(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = html.unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


MONTHS = {
    m: i
    for i, m in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"],
        start=1,
    )
}

WIKI_ROUND_HEADINGS = {
    "preliminary round": "Preliminary Round",
    "qualifying round": "Qualifying Round",
    "qualifying rounds": "Qualifying Round",
    "first qualifying round": "First Qualifying Round",
    "second qualifying round": "Second Qualifying Round",
    "first round": "First Round",
    "second round": "Second Round",
    "third round": "Third Round",
    "group stage": "Group Stage",
    "round of 32": "Round of 32",
    "round of 16": "Round of 16",
    "quarter-finals": "Quarter-finals",
    "quarterfinals": "Quarter-finals",
    "semi-finals": "Semi-finals",
    "semifinals": "Semi-finals",
    "final": "Final",
}

SUBPAGE_ROUNDS = {
    "qualifying_round": "Qualifying Round",
    "qualifying_rounds": "Qualifying Round",
    "first_round": "First Round",
    "second_round": "Second Round",
    "group_stage": "Group Stage",
}


def parse_wiki_page(title: str, text: str, start_year: int) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    problems: list[str] = []
    # Track section headings to label rounds.
    tokens = []
    for m in re.finditer(r'<h([2-4])[^>]*>(.*?)</h\1>|class="footballbox"', text, re.S):
        if m.group(0).startswith("<h"):
            tokens.append(("h", _clean(m.group(2))))
        else:
            tokens.append(("b", m.end()))
    sub_round = ""
    for suffix, label in SUBPAGE_ROUNDS.items():
        if title.endswith("_" + suffix):
            sub_round = label
    current_round = sub_round
    for i, (kind, val) in enumerate(tokens):
        if kind == "h":
            key = val.lower().replace("–", "-").strip()
            if key in WIKI_ROUND_HEADINGS:
                current_round = WIKI_ROUND_HEADINGS[key]
            elif key in {"first leg", "second leg", "summary", "matches"}:
                pass
            continue
        b = text[val: val + 15000]
        nxt = b.find('class="footballbox"')
        if nxt > 0:
            b = b[:nxt]

        def cell(cls: str) -> str:
            mm = re.search(r'<t[dh][^>]*class="' + cls + r'"[^>]*>(.*?)</t[dh]>', b, re.S)
            return mm.group(1) if mm else ""

        def team(cls: str) -> tuple[str, str]:
            frag = cell(cls)
            name = _clean(frag)
            name = re.sub(r"\s*\[[^\]]*\]\s*$", "", name).strip()
            alts = re.findall(r'alt="([^"]+)"', frag)
            return name, (alts[0] if alts else "")

        home, hc = team("fhome")
        away, ac = team("faway")
        score = _clean(cell("fscore"))
        if not home or not away:
            problems.append(f"{title}: box without teams")
            continue
        if "cancel" in score.lower():
            continue
        sm = re.match(r"^(\d+)\s*[–\-]\s*(\d+)", score)
        if not sm:
            problems.append(f"{title}: unparsed score {score!r} ({home} v {away})")
            continue
        fd = re.search(r'class="fdate"[^>]*>(.*?)</div>', b, re.S)
        fdate = _clean(fd.group(1)) if fd else ""
        date = None
        iso = re.search(r"(\d{4}-\d\d-\d\d)", fdate)
        if iso:
            date = iso.group(1)
        else:
            dt = re.search(r'datetime="(\d{4}-\d\d-\d\d)', b[:4000])
            if dt:
                date = dt.group(1)
            else:
                dm = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", fdate)
                if dm and dm.group(2).lower() in MONTHS:
                    date = f"{int(dm.group(3)):04d}-{MONTHS[dm.group(2).lower()]:02d}-{int(dm.group(1)):02d}"
        if not date:
            problems.append(f"{title}: no date ({home} {score} {away}; fdate={fdate!r})")
            continue
        rows.append(
            dict(
                competition=UEL,
                season=season_label(start_year),
                date=date,
                round=current_round,
                home=home,
                away=away,
                home_goals=int(sm.group(1)),
                away_goals=int(sm.group(2)),
                source=SRC_WIKI,
                home_country=hc,
                away_country=ac,
            )
        )
    return rows, problems


def parse_wikipedia(refresh: bool, offline: bool) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    problems: list[str] = []
    for y in range(1971, 2009):
        for title, text in wiki_season_pages(y, refresh, offline):
            r, p = parse_wiki_page(title, text, y)
            rows.extend(r)
            problems.extend(p)
    return rows, problems


# ---------------------------------------------------------------------------
# Club-name canonicalisation
# ---------------------------------------------------------------------------

# Historical spellings inside matches.csv that refer to the same club as the
# modern canonical name. (VfB Leipzig "Leipzig" and "Pisa SC" are NOT merged:
# they are kept as matches.csv records them and are distinct from RB Leipzig.)
LEAGUE_HISTORY_ALIASES = {
    "M'Gladbach": "M'gladbach",
    "Frankfurter SG Eintracht": "Ein Frankfurt",
    "SV Bayer 04 Leverkusen": "Leverkusen",
    "Dusseldorf": "Fortuna Dusseldorf",
}

# Source names that must never be matched to a league club by the generic matcher.
NEVER_LEAGUE_MATCH = {
    "FC Inter",  # FC Inter Turku (Finland), not Inter Milan
    "Rabat Ajax",  # Malta
    "Aris Bonnevoie",  # Luxembourg
    "Inter Cardiff",
    "Inter CableTel",
}

# Explicit mappings onto canonical matches.csv names (league clubs).
LEAGUE_ALIASES = {
    "Español": "Espanyol",
    "Roda": "Roda JC",
    "FC Cologne": "FC Koln",
    "Köln": "FC Koln",
    "Koln": "FC Koln",
    "Académica de Coimbra": "Académica",
    "Vitória S.C.": "Vitória de Guimarães",
    "Vitória Setúbal": "Vitória de Setúbal",
    "União de Leiria": "Leiria",
    "Adana Demirspor": "Ad. Demirspor",
    "AC Chievo Verona": "Chievo",
    "Laval": "Stade Laval",
    "Frankfurter SG Eintracht": "Ein Frankfurt",
}

# Non-league clubs (and league clubs the matcher misses): variant -> canonical.
EURO_ALIASES: dict[str, str] = {}


def _alias(canonical: str, *variants: str) -> None:
    EURO_ALIASES[canonical] = canonical
    for v in variants:
        EURO_ALIASES[v] = canonical


_alias("AaB", "Aalborg BK")
_alias("AGF", "Aarhus GF")
_alias("AIK", "AIK Solna")
_alias("APOEL", "APOEL Nikosia", "Apoel Nicosia")
_alias("Aarau", "FC Aarau")
_alias("Aberdeen", "Abderden")
_alias("Admira Wacker", "Admira/Wacker", "Admira Wien", "FC Admira Wacker Modling")
_alias("Anorthosis Famagusta", "Anorthosis")
_alias("Antwerp", "Royal Antwerp", "Royal Antwerp FC")
_alias("Argeș Pitești", "Arges Pitesti", "Argeş Piteşti")
_alias("Aris Thessaloniki", "Aris", "Aris Salonika")
_alias("ASA Târgu Mureș", "ASA Targu Mures")
_alias("Astana", "FC Astana")
_alias("Atlantas", "FK Atlantas")
_alias("Austria Wien", "Austria Vienna", "Austria Memphis")
_alias("Åtvidabergs FF", "Atvidabergs FF", "Åtvidaberg")
_alias("Atyrau", "FK Atyrau")
_alias("B 1903", "B1903", "B 1903 Kobenhavn")
_alias("B36 Tórshavn", "B36", "B36 Torshavn")
_alias("B68 Toftir", "B68")
_alias("Baku", "FK Baku")
_alias("Ballymena United", "Ballymena")
_alias("Banga", "FC Banga")
_alias("Bangor City", "Bangor")
_alias("Baník Ostrava", "Banik Ostrava")
_alias("Basel", "FC Basel")
_alias("Beroe", "Beroe Stara Zagora", "PFC Beroe")
_alias("Bodø/Glimt", "Bodo/Glimt")
_alias("Bohemians", "Bohemian")  # Dublin; Prague handled separately
_alias("Bohemians Prague", "Bohemians Praha", "Bohemians 1905", "Bohemians ČKD Praha", "Bohemians EKD Praha")
_alias("Borac Čačak", "Borac Cacak")
_alias("Botev Plovdiv", "Bulgaria No. 3")  # ESPN placeholder, identified via RSSSF 2013-14
_alias("Brage", "IK Brage")
_alias("Brann", "SK Brann")
_alias("Brøndby", "Brøndby IF", "Brondby IF")
_alias("Brotnjo", "NK Brotnjo")
_alias("Budućnost Podgorica", "Buducnost Podgorica", "FK Buducnost Podgorica", "Buducnost")
_alias("Carl Zeiss Jena", "FC Carl Zeiss Jena")
_alias("Cercle Brugge", "Cercle Brugge KSV")
_alias("CFR Cluj", "CFR Cluj-Napoca")
_alias("Charleroi", "Royal Charleroi SC")
_alias("Chornomorets Odesa", "Chornomorets", "FC Chornomorets Odessa")
_alias("Club Brugge", "Club Brugge KV")
_alias("Copenhagen", "F.C. København", "Kobenhavn", "KB Kobenhavn", "KB")
_alias("Cork City", "Cork")
_alias("Crvena Zvezda", "Red Star Belgrade")
_alias("CSKA Moscow", "CSKA Moskva")
_alias("Cwmbran Town", "Cwmbrân Town")
_alias("Dacia Chișinău", "Dacia Chisinau", "FC Dacia")
_alias("Debrecen", "Debreceni VSC")
_alias("Dinamo București", "Dinamo Bucuresti", "Dinamo Bucaresti")
_alias("Dinamo Kyiv", "Dinamo Kiev", "Dynamo Kyiv")
_alias("Dinamo Minsk", "Dynamo Brest" and "Dinamo Minsk", "Dinamo-93 Minsk")
_alias("Dinamo Brest", "Dynamo Brest")
_alias("Dinamo Moscow", "Dinamo Moskva", "Dynamo Moscow")
_alias("Dinamo Tirana", "Dinamo City")
_alias("Djurgården", "Djurgårdens IF", "Djurgardens IF")
_alias("Dnipro Dnipropetrovsk", "Dnepr Dnepropetrovsk", "Dnipro")
_alias("Domžale", "NK Domzale")
_alias("Dunajská Streda", "Dunajska Streda", "DAC Dunajská Streda")
_alias("EB/Streymur", "EB / Streymur", "EB Streymur")
_alias("Ekranas", "FK Ekranas")
_alias("Elbasani", "KS Elbasani", "AF Elbasani")
_alias("Elfsborg", "IF Elfsborg")
_alias("Esbjerg", "Esbjerg FB", "Esbjerg fB")
_alias("FC Santa Coloma", "Santa Coloma")
_alias("FC Tbilisi", "Tbilisi")
_alias("FC Yerevan", "Yerevan")
_alias("Ferencváros", "Ferencvaros")
_alias("FH Hafnarfjordur", "FH")
_alias("Flamurtari Vlorë", "Flamurtari", "KS Flamurtari Vlore", "KS Flamurtari Vlorë")
_alias("Flora Tallinn", "Flora", "FC Flora Tallin")
_alias("Fola Esch", "CS Fola Esch")
_alias("Folgore", "SS Folgore Falciano", "S.S. Folgore Falciano Calcio")
_alias("Fram Reykjavik", "Fram")
_alias("Fredrikstad", "Fredrikstad FK")
_alias("Frem", "BK Frem")
_alias("Genk", "KRC Genk", "Racing Genk")
_alias("Gent", "KAA Gent")
_alias("Glenavon", "Glenavon FC")
_alias("Gorica", "HNK Gorica", "ND Gorica", "HIT Gorica")
_alias("Górnik Zabrze", "Gornik Zabrze")
_alias("Grasshoppers", "Grasshopper", "Grasshoppers Zurich", "Grasshoppers Zürich")
_alias("Grevenmacher", "CS Grevenmacher")
_alias("Gwardia Warsaw", "Gwardia Warszawa")
_alias("Győri ETO", "Gyori ETO", "Györi ETO FC", "Gyor")
_alias("Haka", "FC Haka", "Haka Valkeakoski")
_alias("Hammarby", "Hammarby IF")
_alias("Ħamrun Spartans", "Hamrun Spartans")
_alias("Hapoel Be'er Sheva", "Hapoel Be'er")
_alias("Hapoel Kiryat Shmona", "Hapoel Ironi Kiryat Shmona", "Ironi Kiryat Shmona")
_alias("Hapoel Tel Aviv", "Hapoel Tel-Aviv")
_alias("HB Tórshavn", "HB", "HB Torshavn")
_alias("Hearts", "Heart of Midlothian")
_alias("Hibernian", "Hibernian FC")
_alias("HJK Helsinki", "HJK")
_alias("Honka", "FC Honka")
_alias("Honvéd", "Budapest Honvéd", "Budapesti Honvéd", "Budapest Honved SE", "Kispest Honved", "Kispesti Honved", "Kispesti Honvéd")
_alias("Hvidovre", "Hvidovre IF")
_alias("ÍBV", "IBV", "IB Vestmannaeyja")
_alias("IFK Göteborg", "IFK Goteborg")
_alias("IFK Norrköping", "IFK Norrkoping", "Norrköping")
_alias("Ilves", "FC Ilves", "Ilves Tampere")
_alias("Inter Bratislava", "FK Inter Bratislava", "Inter Slovnaft Bratislava")
_alias("Inter Turku", "FC Inter Turku", "FC Inter")
_alias("Iskra Danilovgrad", "Iskra")
_alias("Jazz", "FC Jazz")
_alias("Kairat", "Kairat Almaty", "Alma-Ata")
_alias("Kapaz", "FK Kapaz")
_alias("Karl-Marx-Stadt", "FC Karl-Marx-Stadt")
_alias("Keflavík", "Keflavik", "IB Keflavik")
_alias("Koper", "FC Koper")
_alias("Košice", "Kosice", "MFK Kosice", "Lokomotíva Košice")
_alias("KR Reykjavik", "KR")
_alias("KuPS", "KuPS Kuopio", "Kuopion PS", "KPT", "KPT Kuopio")
_alias("Kuusysi", "FC Kuusysi", "Kuusysi Lahti")
_alias("La Fiorita", "Fiorita")
_alias("Lantana Tallinn", "Lantana")
_alias("Lausanne-Sport", "Lausanne", "Lausanne Sports", "Lausanne-Sports")
_alias("Lech Poznań", "Lech Poznan")
_alias("Levadia Tallinn", "Levadia", "FC Levadia Tallinn", "Levadia Maardu")
_alias("Levski Sofia", "Levksi Sofia", "Levski Spartak Sofia", "Levski-Spartak", "Levski-Spartak Sofia")
_alias("Libertas", "AC Libertas")
_alias("Liepājas Metalurgs", "Liepajas Metalurgs", "FK Metalurgs")
_alias("Lillestrøm", "Lillestrom")
_alias("Lincoln Red Imps", "Lincoln FC")
_alias("Litex Lovech", "Liteks Lovetch", "PFC Litex Lovech")
_alias("ŁKS Łódź", "LKS Lodz", "LKS Łódź")
_alias("Lokomotiv Moscow", "Lokomotiv Moskva")
_alias("Lokomotiv Plovdiv", "PFC Lokomotiv Plovdiv")
_alias("Lokomotiv Tbilisi", "Locomotive Tbilisi")
_alias("Ludogorets Razgrad", "PFC Ludogorets Razgrad")
_alias("Lugano", "FC Lugano")
_alias("Luzern", "FC Luzern")
_alias("Lyn Oslo", "Lyn")
_alias("Lyngby", "Lyngby BK", "Lyngby Boldklub")
_alias("Maccabi Petah Tikva", "Maccabi Petah-Tikva")
_alias("Maccabi Tel Aviv", "Maccabi Tel-Aviv")
_alias("Magdeburg", "1. FC Magdeburg")
_alias("Magpies", "FC Bruno's Magpies")
_alias("Makedonija", "FK Makedonija")
_alias("Malmö FF", "Malmo FF", "Malmö")
_alias("Maribor", "NK Maribor")
_alias("Marsaxlokk", "Marsaxlokk FC")
_alias("Mechelen", "KV Mechelen")
_alias("Metalist Kharkiv", "FC Metalist Kharkiv")
_alias("Metalurg Skopje", "Metalurg")
_alias("Metalurh Donetsk", "Metalurg Donetsk")
_alias("Midtjylland", "FC Midtjylland")
_alias("Mika", "Mika Ashtarak")
_alias("FK Milano", "Milano")
_alias("Milsami Orhei", "FC Milsami")
_alias("FC Minsk", "Minsk")
_alias("Mlada Boleslav", "Mladá Boleslav")
_alias("Mogren", "FK Mogren")
_alias("Molde", "Molde FK")
_alias("Moss", "Moss FK")
_alias("MTK Budapest", "MTK", "MTK Hungaria", "MTK Hungária")
_alias("MyPa", "MYPA")
_alias("Næstved", "Naestved", "Naestved BK")
_alias("Narva Trans", "JK Narva Trans", "Trans Narva")
_alias("Neftçi Baku", "Neftchi", "Neftçi", "Neftchi Baku PFC", "Neftchi PFC Baku")
_alias("Neuchâtel Xamax", "Neuchatel Xamax FC")
_alias("Nordsjælland", "FC Nordsjælland", "Nordsjaelland")
_alias("NSÍ Runavík", "NSI", "NSÍ")
_alias("Obilić", "FK Obilic")
_alias("Odense", "Odense BK", "Odense Boldklub", "OB")
_alias("Olimpija Ljubljana")
_alias("Olympiacos")
_alias("Örebro", "Örebro SK", "Orebro SK")
_alias("Örgryte", "Örgryte IS", "Orgryte IS")
_alias("Östers IF", "Osters IF", "Öster")
_alias("Oțelul Galați", "Otelul Galati", "Oţelul Galaţi")
_alias("Partizan Belgrade", "Partizan")
_alias("Partizani Tirana", "FK Partizani Tirana", "Partizani")
_alias("Pelister", "Pelister Bitola")
_alias("Petrolul Ploiești", "Petrolul Ploiesti")
_alias("Pobeda", "FK Pobeda")
_alias("Pogoń Szczecin", "Pogon Szczecin")
_alias("Politehnica Timișoara", "FC Politehnica Timisoara")
_alias("Polonia Warsaw", "Polonia Warszawa")
_alias("Progrès Niederkorn", "Progres Niederkorn", "Progres Niedercorn")
_alias("Publikum Celje", "Publikum", "CMC Publikum")
_alias("Qarabağ", "FK Qarabag", "Qarabag FK")
_alias("Raba ETO Győr", "Raba ETO Gyor", "Rába ETO Győr")
_alias("Rabotnicki", "FK Rabotnicki")
_alias("Radnički Niš", "Radnicki Nis")
_alias("Randers", "Randers FC")
_alias("Ranger's", "Rànger's")
_alias("Rapid București", "Rapid Bucuresti")
_alias("Rapid Wien", "Rapid Vienna")
_alias("Red Bull Salzburg", "Salzburg", "RB Salzburg", "Austria Salzburg", "Casino Salzburg", "Wüstenrot Salzburg", "SV Austria Salzburg")
_alias("Ried", "SV Josko Ried")
_alias("Rīga", "Riga FC")
_alias("Rijeka", "HNK Rijeka")
_alias("Rosenborg", "Rosenborg BK")
_alias("Ruch Chorzów", "Ruch Chorzow")
_alias("Rudar Pljevlja", "FK Rudar Pljevlja")
_alias("Ružomberok", "MFK Ruzomberok")
_alias("Samtredia", "FC Samtredia")
_alias("Sarajevo", "FK Sarajevo")
_alias("Servette", "Servette Geneve")
_alias("Shkëndija", "Shkendija", "KF Shkëndija")
_alias("Sileks", "FK Sileks", "FK Sileks ")
_alias("Silkeborg", "Silkeborg IF")
_alias("Sion", "FC Sion")
_alias("Široki Brijeg", "Siroki Brijeg", "NK Siroki Brijeg")
_alias("Śląsk Wrocław", "Slask Wroclaw")
_alias("Slavia Mozyr", "FC Slavia Mozyr", "MPKC Mozyr")
_alias("Slavia Prague", "Slavia Praha")
_alias("Slavia Sofia", "PFC Slavia Sofia")
_alias("Slovan Bratislava", "SK Slovan Bratislava")
_alias("Liberec", "Slovan Liberec")
_alias("Sloga Jugomagnat", "Sloga Jugomagnat Skopje")
_alias("Sparta Prague", "Sparta Praha", "AC Sparta Praha")
_alias("Spartak Moscow", "Spartak Moskva")
_alias("Spartak Trnava", "FC Spartak Trnava", "Spartak TAZ Trnava")
_alias("Spartak Zlatibor Voda", "Spartak")
_alias("Sportul Studențesc", "Sportul Studenţesc")
_alias("Standard Liège", "Standard Liege")
_alias("IK Start", "Start")
_alias("Steaua București", "Steaua Bucuresti", "Steaua Bucharest")
_alias("Strømsgodset", "Stromsgodset", "Stromsgodset IF")
_alias("Sturm Graz", "SK Sturm Graz")
_alias("Sūduva", "FK Suduva")
_alias("Sutjeska Nikšić", "FK Sutjeska")
_alias("Teplice", "FK Teplice")
_alias("Teuta", "KS Teuta", "Teuta Durrës")
_alias("The New Saints", "Total Network Solutions")
_alias("Thun", "FC Thun")
_alias("Timișoara", "FC Timisoara")
_alias("Tirana", "KF Tirana", "SK Tirana")
_alias("Tiraspol", "FC Tiraspol")
_alias("Tobol", "Tobol Kostanay")
_alias("Torpedo Moscow", "Torpedo Moskva")
_alias("Tromsø", "Tromso")
_alias("Újpest", "Ujpesti", "Újpesti Dózsa", "Ujpesti Dozsa SC")
_alias("Universitatea Craiova", "FC Universitatea Craiova")
_alias("Vaduz", "FC Vaduz")
_alias("Vålerenga", "Valerenga IF", "Vålerengen")
_alias("Valur", "Valur Reykjavik")
_alias("Vardar", "Vardar Skopje")
_alias("Vasas", "Vasas SC", "Budapesti Vasas")
_alias("Vaslui", "FC Vaslui")
_alias("Vejle", "Vejle BK")
_alias("Velež Mostar", "Velez Mostar", "RŠD Velež")
_alias("Ventspils", "FK Ventspils")
_alias("Vėtra", "FK Vetra")
_alias("Viking", "Viking FK")
_alias("Víkingur Gøta", "Vikingur")
_alias("Víkingur Reykjavík", "Víkingur", "Vikingur Reykjavik")
_alias("Vllaznia", "FK Vllaznia", "Vllaznia Shkoder", "Vllaznia Shkodër")
_alias("VOEST Linz", "SK VOEST Linz", "VÖEST Linz", "VÖEST")
_alias("VPS", "VPS Vaasa")
_alias("Widzew Łódź", "Widzew Lodz")
_alias("Wisła Kraków", "Wisla Krakow")
_alias("WIT Georgia", "Wit Georgia Tbilisi")
_alias("Young Boys", "BSC Young Boys")
_alias("Zagłębie Lubin", "Zaglebie Lubin")
_alias("Žalgiris Vilnius", "Zalgiris Vilnius", "FK Zalgiris Vilnius", "Žalgiris", "VMFD Zalgiris")
_alias("Zenit St. Petersburg", "Zenit Saint Petersburg", "Zenit St Petersburg", "Zenit", "Zenit Leningrad")
_alias("Zestafoni", "FC Zestafoni", "Zestaponi", "Margveti Zestaponi")
_alias("Zeta", "FK Zeta")
_alias("Zimbru Chișinău", "Zimbru Chisinau")
_alias("Zorya Luhansk", "FC Zorya Luhansk", "Zorya Voroshilovgrad")
_alias("Zrinjski Mostar", "HSK Zrinjski Mostar")
_alias("Zulte Waregem", "Zulte-Waregem", "S.V. Zulte Waregem", "Waregem")
_alias("Zürich", "FC Zürich", "FC Zurich")
_alias("Anderlecht", "RSC Anderlecht")
_alias("Austria Klagenfurt")
_alias("Beitar Jerusalem")
_alias("Brøndby")
_alias("Daugava Rīga", "Daugava Riga")
_alias("Dukla Prague", "Dukla Praha")
_alias("Dukla Banská Bystrica", "Dukla Banska Bistryka")
_alias("Etar", "Etar Tarnovo")
_alias("Fuglafjørður", "IF Fuglafjordur", "IF Fuglafjørdur")
_alias("Häcken", "BK Häcken")
_alias("Holbæk", "Holbæk B&I")
_alias("Jagiellonia Białystok", "Jagiellonia Bialystok", "Jagiellonia Bialystock")
_alias("Køge", "HB Koge", "Koge BK")
_alias("Lokomotiv Leipzig", "Lokomotive Leipzig")
_alias("Molenbeek", "RWD Molenbeek", "R.W.D. Molenbeek", "Racing White")
_alias("OFI Crete", "OFI")
_alias("OFK Belgrade", "OFK Beograd")
_alias("Petrovac", "OFK Petrovac")
_alias("Skeid", "Skeid Oslo")
_alias("Skonto", "Skonto Riga")
_alias("Stabaek", "Stabæk")
_alias("Tirol Innsbruck", "FC Tirol", "Swarovski Tirol", "Wacker Innsbruck", "SSW Innsbruck")
_alias("Vác", "Váci Izzó MTE", "Dunakanyar-Vac")
_alias("Videoton", "Fehérvár")
_alias("Zalaegerszeg", "Zalaegerszegi TE")
_alias("Žilina", "MSK Zilina")
_alias("AEK Athens")
_alias("AEL Limassol", "AEL")
_alias("Ararat Yerevan", "FC Ararat")
_alias("Austria Salzburg")  # placeholder, overridden below if needed
_alias("BATE Borisov")
_alias("Celje", "NK Celje", "Publikum")
_alias("Cherno More")
_alias("CSKA Sofia", "CDNA Sofia", "CSKA Septemvriysko Zname")
_alias("Derry City")
_alias("Dinamo Tbilisi")
_alias("Dinamo Zagreb", "Croatia Zagreb")
_alias("FCSB")
_alias("Hajduk Split")
_alias("Legia Warsaw")
_alias("Maribor")
_alias("Omonia", "Omonia Nicosia")
_alias("Panathinaikos")
_alias("PAOK")
_alias("Shakhtar Donetsk")
_alias("Sheriff Tiraspol")
_alias("Slovan Liberec")
_alias("Steaua București")

# Publikum was mapped to Celje above by mistake if both exist; keep Publikum separate.
EURO_ALIASES["Publikum"] = "Celje"
EURO_ALIASES["CMC Publikum"] = "Celje"
# Austria Salzburg (historical name of Red Bull Salzburg) -> Red Bull Salzburg
EURO_ALIASES["Austria Salzburg"] = "Red Bull Salzburg"
# Slovan Liberec is commonly "Liberec" in some feeds; keep one name.
EURO_ALIASES["Slovan Liberec"] = "Slovan Liberec"
EURO_ALIASES["Liberec"] = "Slovan Liberec"

_alias("Floriana", "Floriana FC")
_alias("Jagodina", "FK Jagodina")
_alias("NSÍ Runavík", "NSI Runavik", "NSÍ Runavík")
_alias("Sutjeska Nikšić", "Sutjeska Niksic", "Sutjeska Nikšić", "FK Sutjeska")
_alias("TJ Vítkovice", "TJ Vitkovice")
_alias("Diósgyőri VTK", "Diosgyor VTK")
_alias("Vitesse", "Vitesse Arnhem")
_alias("Viborg", "Viborg FF")
_alias("Vorskla", "Vorskla Poltava")
_alias("Ulysses Yerevan", "Uliss Yerevan", "Ulisses")
_alias("UTA Arad", "UT Arad")
_alias("Artmedia Petržalka", "Artmedia Bratislava", "Petrzalka Akademia")
_alias("Željezničar", "Zeljeznicar Sarajevo")
_alias("Halmstads BK", "Halmstad")
_alias("Helsingborgs IF", "Helsingborg")
_alias("Haverfordwest County", "Haverfordwest")
_alias("Inter Baku", "Inter Baku PIK")
_alias("Kalmar FF", "Kalmar")
_alias("KPV Kokkola", "KPV")
_alias("Krylia Sovetov", "Krylia Sovetov Samara")
_alias("Kryvbas Kryvyi Rih", "Kryvbas KR")
_alias("LASK", "LASK Linz")
_alias("MTZ-RIPO Minsk", "MTZ-RIPO")
_alias("Dnepr Mogilev", "Dnepr-Transmash")
_alias("ML Vitebsk", "FC Vitebsk")
_alias("NS Mura", "Mura")
_alias("Lokomotiva Zagreb", "NK Lokomotiva")
_alias("Nõmme Kalju", "Kalju", "Nomme Kalju")
_alias("Celje", "Publikum Celje")
_alias("Beveren", "KSK Beveren")
_alias("Lokeren", "KSC Lokeren")
_alias("Westerlo", "KVC Westerlo")
_alias("UE Sant Julia", "Sant Julià", "UE Sant Julia")
_alias("Tatabánya", "Tatabányai Bányász")
_alias("Odd", "Odd Grenland", "Odds BK")
_alias("Sigma Olomouc", "Olomouc")
_alias("Rad Belgrade", "Rad")
_alias("Larissa", "AE Larisa")
_alias("Kalev Sillamäe", "Sillamae Kalev", "Kalev Sillamae")
_alias("Spora Luxembourg", "Spora Luxemburg")
_alias("Slaven Belupo", "Slaven Belupo Koprivnica", "NK Slaven Koprivnica")
_alias("Skënderbeu", "Skenderbeu", "Skenderbeu Korce")
_alias("Shkëndija", "Shkëndija 79")
_alias("FBK Kaunas", "Kaunas")
_alias("FK Siauliai", "FA Siauliai")
_alias("Târgu Mureș", "ASA Târgu Mureș")
_alias("MTK Budapest", "Budapesti Voros Lobogo")
_alias("Inter Cardiff", "Inter CableTel")
_alias("Limerick", "Limerick FC", "Limerick United")
_alias("Ashdod", "Moadon Sport Ashdod")
_alias("Pécs", "Pécsi Munkás")
EURO_ALIASES["Makedonija"] = "Makedonija Skopje"
EURO_ALIASES["FK Makedonija"] = "Makedonija Skopje"
_alias("Tavriya Simferopol", "Tavriya Symferopol")
_alias("Thor Akureyri", "Thor")
_alias("Cardiff Metropolitan", "Cardiff MU")
_alias("Celik Niksic", "Celik")
_alias("Mikkelin Palloilijat", "MP")
_alias("VSS Košice", "VSS")

EURO_ALIASES["ASA Târgu Mureș"] = "Târgu Mureș"
EURO_ALIASES["ASA Targu Mures"] = "Târgu Mureș"
EURO_ALIASES["Shakhtyor Soligorsk"] = "Shakhter Soligorsk"
EURO_ALIASES["Khazar Lenkoran"] = "Khazar Lankaran"
EURO_ALIASES["Timișoara"] = "Politehnica Timișoara"
EURO_ALIASES["FC Timișoara"] = "Politehnica Timișoara"
EURO_ALIASES["FC Timisoara"] = "Politehnica Timișoara"
EURO_ALIASES["Brașov"] = "Steagul Roșu Brașov"
EURO_ALIASES["Nitra"] = "Plastika Nitra"
EURO_ALIASES["Karl-Marx-Stadt"] = "Wismut Karl-Marx-Stadt"
EURO_ALIASES["SC Wismut Karl-Marx-Stadt"] = "Wismut Karl-Marx-Stadt"
EURO_ALIASES["FC Karl-Marx-Stadt"] = "Wismut Karl-Marx-Stadt"

CZECH_BOHEMIANS = {"CZE", "TCH", "Czechoslovakia", "Czech Republic"}


def _fold(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip()


class Canonicalizer:
    def __init__(self, matches_df: pd.DataFrame) -> None:
        recent = matches_df[matches_df["season"] >= "2015-16"]
        ordered = list(
            dict.fromkeys(
                sorted(set(recent["home"]) | set(recent["away"]))
                + sorted(set(matches_df["home"]) | set(matches_df["away"]))
            )
        )
        self.league_teams = set(ordered)
        self.matcher = build_team_matcher(ordered)
        self.unmapped_log: dict[str, int] = {}

    def __call__(self, name: str, country: str = "", team_id: str = "") -> str:
        name = re.sub(r"\s+", " ", str(name)).strip()
        # ESPN team id 8258 is Inter Baku, displayed simply as "Inter".
        if str(team_id) == "8258":
            return "Inter Baku"
        if name == "Bohemians" and country in CZECH_BOHEMIANS:
            return "Bohemians Prague"
        if name in LEAGUE_ALIASES and LEAGUE_ALIASES[name] in self.league_teams:
            return LEAGUE_ALIASES[name]
        if name in EURO_ALIASES:
            target = EURO_ALIASES[name]
            # If the alias target is itself a league club spelling, keep league spelling.
            if target in self.league_teams:
                return LEAGUE_HISTORY_ALIASES.get(target, target)
            return target
        if name not in NEVER_LEAGUE_MATCH:
            hit = self.matcher(name)
            if hit:
                return LEAGUE_HISTORY_ALIASES.get(hit, hit)
        return name


def build(refresh: bool = False, offline: bool = False) -> pd.DataFrame:
    champs = load_champs(refresh, offline)
    rows = parse_champs(champs)
    rows += parse_espn("uefa.champions", UCL, 2016, refresh, offline)
    wiki_rows, problems = parse_wikipedia(refresh, offline)
    rows += wiki_rows
    rows += parse_espn("uefa.europa", UEL, 2009, refresh, offline)
    rows += parse_espn("uefa.europa.conf", UECL, 2021, refresh, offline)
    for s in SUPPLEMENTAL_MATCHES:
        rows.append({**s, "home_country": "", "away_country": "", "home_id": "", "away_id": ""})
    if problems:
        print(f"Wikipedia parse notes ({len(problems)}):", file=sys.stderr)
        for p in problems[:40]:
            print("  ", p, file=sys.stderr)

    df = pd.DataFrame(rows)
    for col in ("home_id", "away_id"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
    matches_df = pd.read_csv(PROCESSED / "matches.csv", usecols=["home", "away", "season"])
    canon = Canonicalizer(matches_df)
    df["home"] = [canon(n, c, i) for n, c, i in zip(df["home"], df["home_country"], df["home_id"])]
    df["away"] = [canon(n, c, i) for n, c, i in zip(df["away"], df["away_country"], df["away_id"])]

    parsed_dates = pd.to_datetime(df["date"])
    df["date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    # engsoccerdata labels the 2009-04-20 semi-final Internazionale-Barcelona as
    # season 2009; it belongs to 2008-09. A spring match (before June) cannot
    # belong to a season starting that same calendar year. COVID-delayed
    # 2019-20 matches played in August 2020 are left in 2019-20.
    start = df["season"].str[:4].astype(int)
    fix = (parsed_dates.dt.month < 6) & (parsed_dates.dt.year == start)
    if fix.any():
        print("season labels corrected from match date:", int(fix.sum()))
        start = start.where(~fix, start - 1)
        df["season"] = [season_label(int(y)) for y in start]
    df["home_goals"] = df["home_goals"].astype(int)
    df["away_goals"] = df["away_goals"].astype(int)
    df["round"] = df["round"].fillna("")

    before = len(df)
    df = df.drop_duplicates(subset=["competition", "date", "home", "away"], keep="first")
    # Same tie listed with reversed home/away on the same date (page overlap) is also a duplicate.
    df["_pair"] = ["|".join(sorted([h, a])) for h, a in zip(df["home"], df["away"])]
    df = df.drop_duplicates(subset=["competition", "date", "_pair"], keep="first").drop(columns="_pair")
    print(f"rows before dedupe {before}, after {len(df)}")

    df = df.sort_values(["competition", "date", "home", "away"], kind="stable")
    return df[COLUMNS].reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="use cached downloads only")
    ap.add_argument("--refresh", action="store_true", help="re-download sources")
    args = ap.parse_args()
    df = build(refresh=args.refresh, offline=args.offline)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"wrote {OUT} ({len(df)} rows)")
    summary = df.groupby("competition")["season"].agg(["count", "min", "max"])
    print(summary.to_string())


if __name__ == "__main__":
    main()
